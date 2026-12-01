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
TARGET_FIELDS = ("match", "subject", "attribute", "condition")
DECISION_FIELDS = {"candidate_id", *GATES, "reason", "checkable_aspect", *TARGET_FIELDS}
IFM_PROMPT_VERSION = "ifm.v2"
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


def required_text(decision, key):
    value = decision.get(key)
    if not isinstance(value, str) or not value.strip():
        raise TechnicalError(f"Invalid IFM field {key}")
    return value.strip()


def update_families(claim, objective, candidates, state, provider, step):
    if not candidates:
        return []
    by_id = {c.candidate.id: c for c in candidates}
    if len(by_id) != len(candidates) or set(by_id) & state.evaluated.keys():
        raise TechnicalError("Candidate ID duplicated or already evaluated")
    raw = provider(claim, objective, candidates, state.compact())
    if not isinstance(raw, list):
        raise TechnicalError("IFM decisions must be an array")
    decisions = {}
    for decision in raw:
        if not isinstance(decision, dict) or set(decision) != DECISION_FIELDS:
            raise TechnicalError("Malformed IFM decision")
        key = required_text(decision, "candidate_id")
        if key not in by_id or key in decisions:
            raise TechnicalError(f"Unexpected or duplicate IFM candidate {key}")
        decisions[key] = decision
    if decisions.keys() != by_id.keys():
        raise TechnicalError("Missing IFM decision")

    new, added, evaluated, groups = {}, {}, {}, {}
    for cid, context in by_id.items():
        decision = decisions[cid]
        gates = [decision.get(name) for name in GATES]
        if any(value not in ("yes", "no") for value in gates):
            raise TechnicalError(f"Missing or unknown feasibility gate for {cid}")
        eligible = all(value == "yes" for value in gates)
        if not eligible and any(decision[key] is not None for key in TARGET_FIELDS):
            raise TechnicalError(f"Target fields must be null for infeasible candidate {cid}")
        aspect = required_text(decision, "checkable_aspect")
        evaluated[cid] = FeasibilityResult(cid, aspect, *(v == "yes" for v in gates),
                                          required_text(decision, "reason"))
        if not eligible:
            continue
        target = Target("T" + cid[1:], cid, context.candidate.slot_id,
                        context.candidate.source_node_id, context.episode_id, context.episode_scope, context.probe_mode,
                        required_text(decision, "subject"), required_text(decision, "attribute"),
                        required_text(decision, "condition"), aspect, context.source_action_id, step)
        match = required_text(decision, "match")
        if match in state.families:
            family = state.families[match]
        elif re.fullmatch(r"NEW:[A-Za-z0-9_-]+", match):
            if match not in groups:
                fid = f"F{len(state.families)+len(new)+1}"
                groups[match] = fid
                new[fid] = Family(fid, target.checkable_aspect, target.episode_id, target.episode_scope, target.probe_mode,
                                  target.condition, target.id, step)
            family = new[groups[match]]
        else:
            raise TechnicalError(f"Unknown family match {match}")
        if (family.episode_id, family.probe_mode) != (target.episode_id, target.probe_mode):
            raise TechnicalError(f"Incompatible family scope or mode for {cid}")
        added.setdefault(family.id, []).append(target)
    state.families.update(new)
    state.evaluated.update(evaluated)
    for fid, targets in added.items():
        state.members.setdefault(fid, []).extend(targets)
    return list(added)


class JointProvider:
    def __init__(self, llm, max_characters):
        self.llm = llm
        self.max_characters = max_characters
        self.last_call_id = None

    def __call__(self, claim, objective, candidates, families):
        self.last_call_id = None
        values = {"claim": claim, "objective": objective, "families": families,
                  "candidates": plain(candidates)}
        user = IFM_USER.substitute({key: json.dumps(value, ensure_ascii=False)
                                    for key, value in values.items()})
        if len(IFM_SYSTEM) + len(user) > self.max_characters:
            raise TechnicalError("IFM input exceeds configured character limit")
        response = self.llm.call("family", IFM_SYSTEM, user)
        self.last_call_id = response.call_id
        result = json.loads(response.text)
        if not isinstance(result, dict) or set(result) != {"decisions"}:
            raise TechnicalError("Malformed joint IFM response")
        return result["decisions"]
