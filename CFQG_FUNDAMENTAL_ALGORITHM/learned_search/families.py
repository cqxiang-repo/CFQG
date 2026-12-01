"""Transactional incremental Feasibility and Family Matching."""
from dataclasses import dataclass, field
import json
from pathlib import Path
import re
from string import Template

from cfqg.schema import FeasibilityResult, plain
from cfqg.utils import digest

from .contracts import TechnicalError

GATES = ("relevant", "checkable", "counterfactual_usable")
DECISION_FIELDS = {"candidate_id", "decision", "reason", "checkable_aspect"}
TARGET_FIELDS = {"match", "subject", "attribute", "condition"}
IFM_PROMPT_VERSION = "ifm.v3"
PROMPT_DIR = Path(__file__).with_name("prompts")
IFM_SYSTEM = (PROMPT_DIR / f"{IFM_PROMPT_VERSION}.system.txt").read_text(encoding="utf-8")
IFM_USER = Template((PROMPT_DIR / f"{IFM_PROMPT_VERSION}.user.txt").read_text(encoding="utf-8"))
IFM_REVISION = digest([IFM_PROMPT_VERSION, IFM_SYSTEM, IFM_USER.template])


@dataclass(frozen=True)
class Target:
    id: str
    candidate_id: str
    slot_id: str
    source_node_id: str
    episode_id: str
    episode_scope: str
    probe_mode: str
    subject: str
    attribute: str
    condition: str
    checkable_aspect: str
    source_action_id: str | None
    step: int


@dataclass(frozen=True)
class Family:
    id: str
    canonical_target: str
    episode_id: str
    episode_scope: str
    probe_mode: str
    condition: str
    first_target_id: str
    first_step: int

    def compact(self):
        return {"id": self.id, "canonical_target": self.canonical_target,
                "episode_id": self.episode_id, "episode_scope": self.episode_scope, "probe_mode": self.probe_mode,
                "condition": self.condition}


@dataclass
class FamilyState:
    families: dict[str, Family] = field(default_factory=dict)
    members: dict[str, list[Target]] = field(default_factory=dict)
    evaluated: dict[str, FeasibilityResult] = field(default_factory=dict)

    def compact(self):
        return [f.compact() for f in self.families.values()]

    def snapshot(self):
        return [{**plain(f), "members": plain(self.members[f.id])}
                for f in self.families.values()]


class IFMFormatError(TechnicalError):
    """The response did not follow the IFM JSON contract."""


def required_text(decision, key, candidate_id=None):
    value = decision.get(key)
    if not isinstance(value, str) or not value.strip():
        location = f" for {candidate_id}" if candidate_id else ""
        raise IFMFormatError(f"Invalid IFM field {key}{location}: expected a nonempty string")
    return value.strip()


def update_families(claim, objective, candidates, state, provider, step, *, diagnostics=None):
    if not candidates:
        return []
    by_id = {c.candidate.id: c for c in candidates}
    if len(by_id) != len(candidates) or set(by_id) & state.evaluated.keys():
        raise TechnicalError("Candidate ID duplicated or already evaluated")
    raw = provider(claim, objective, candidates, state.compact())
    if not isinstance(raw, list):
        raise IFMFormatError("IFM decisions must be an array")
    decisions = {}
    for decision in raw:
        if not isinstance(decision, dict) or set(decision) != DECISION_FIELDS:
            raise IFMFormatError("An IFM row must have candidate_id, decision, reason and checkable_aspect")
        key = required_text(decision, "candidate_id")
        if key not in by_id or key in decisions:
            raise IFMFormatError("IFM rows must use each supplied candidate ID exactly once")
        decisions[key] = decision
    if decisions.keys() != by_id.keys():
        raise IFMFormatError("Missing IFM decision for " + ", ".join(sorted(by_id.keys() - decisions.keys())))
    for cid, decision in decisions.items():
        if decision["decision"] == "UNRESOLVED":
            raise TechnicalError(f"IFM could not decide feasibility or matching for {cid}")

    new, added, evaluated, groups, splits = {}, {}, {}, {}, []
    for cid, context in by_id.items():
        decision = decisions[cid]
        aspect = required_text(decision, "checkable_aspect", cid)
        reason = required_text(decision, "reason", cid)
        verdict = decision["decision"]
        if isinstance(verdict, dict) and set(verdict) == set(GATES):
            gates = [verdict[name] for name in GATES]
            if any(value not in ("yes", "no") for value in gates) or "no" not in gates:
                raise IFMFormatError(f"IFM rejection for {cid} must give yes/no for all three gates and at least one no")
            evaluated[cid] = FeasibilityResult(cid, aspect, *(v == "yes" for v in gates), reason)
            continue
        if not isinstance(verdict, dict) or set(verdict) != TARGET_FIELDS:
            raise IFMFormatError(f"IFM decision for {cid} must contain match, subject, attribute and condition, "
                                 "or the three rejection gates, or UNRESOLVED")
        match = required_text(verdict, "match", cid)
        subject = required_text(verdict, "subject", cid)
        attribute = required_text(verdict, "attribute", cid)
        condition = required_text(verdict, "condition", cid)
        if not re.fullmatch(r"(?:F[1-9][0-9]*|NEW:[A-Za-z0-9_-]+)", match):
            raise IFMFormatError(f"Invalid IFM match syntax for {cid}: expected a Family ID or NEW:<group>")
        evaluated[cid] = FeasibilityResult(cid, aspect, True, True, True, reason)
        target = Target("T" + cid[1:], cid, context.candidate.slot_id,
                        context.candidate.source_node_id, context.episode_id, context.episode_scope, context.probe_mode,
                        subject, attribute, condition, aspect,
                        context.source_action_id, step)
        scope = (target.episode_id, target.probe_mode)
        if match in state.families:
            family = state.families[match]
        elif match.startswith("NEW:"):
            partitions = groups.setdefault(match, {})
            if scope not in partitions:
                fid = f"F{len(state.families)+len(new)+1}"
                if partitions:
                    splits.append({"candidate_id": cid, "reported_group": match, "family_id": fid,
                                   "episode_id": target.episode_id, "probe_mode": target.probe_mode})
                partitions[scope] = fid
                new[fid] = Family(fid, target.checkable_aspect, target.episode_id, target.episode_scope, target.probe_mode,
                                  target.condition, target.id, step)
            family = new[partitions[scope]]
        else:
            raise TechnicalError(f"Unknown family match {match}")
        if (family.episode_id, family.probe_mode) != (target.episode_id, target.probe_mode):
            raise TechnicalError(f"Incompatible family scope or mode for {cid}")
        added.setdefault(family.id, []).append(target)
    state.families.update(new)
    state.evaluated.update(evaluated)
    for fid, targets in added.items():
        state.members.setdefault(fid, []).extend(targets)
    if diagnostics is not None:
        diagnostics.extend(splits)
    return list(added)


class JointProvider:
    def __init__(self, llm, max_characters):
        self.llm = llm
        self.max_characters = max_characters
        self.last_call_id = None

    def __call__(self, claim, objective, candidates, families, *, format_correction=None):
        self.last_call_id = None
        candidate_rows = plain(candidates)
        for row in candidate_rows:
            row["eligible_family_ids"] = [family["id"] for family in families
                                           if (family["episode_id"], family["probe_mode"]) ==
                                              (row["episode_id"], row["probe_mode"])]
        values = {"claim": claim, "objective": objective, "families": families, "candidates": candidate_rows,
                  "format_correction": format_correction}
        user = IFM_USER.substitute({key: json.dumps(value, ensure_ascii=False)
                                    for key, value in values.items()})
        if len(IFM_SYSTEM) + len(user) > self.max_characters:
            raise TechnicalError("IFM input exceeds configured character limit")
        response = self.llm.call("family", IFM_SYSTEM, user)
        self.last_call_id = response.call_id
        try:
            result = json.loads(response.text)
        except (json.JSONDecodeError, TypeError) as exc:
            raise IFMFormatError("Expected one valid JSON object for IFM") from exc
        if not isinstance(result, dict) or set(result) != {"decisions"}:
            raise IFMFormatError("Expected exactly one top-level key: decisions")
        return result["decisions"]
