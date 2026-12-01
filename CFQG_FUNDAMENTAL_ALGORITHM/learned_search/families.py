"""Transactional incremental Feasibility and Family Matching."""
from dataclasses import dataclass, field
import json
import re

from cfqg.schema import FeasibilityResult, plain
from cfqg.utils import digest

from .contracts import TechnicalError

GATES = ("relevant", "checkable", "counterfactual_usable")
MATCH_PROMPT = """Use the feasibility criteria above for all provided candidates.
An FE may be present but still leave a specific detail unknown. Consider its
definition and the source condition. Never infer missing or false facts from null.
Use the provided probe_mode and episode_id. Among valid targets, match only the
same concrete episode, object, attribute or event test, and compatible condition.
Grouping by broad topic is invalid. For an existing family use its ID. For new
families use NEW:<group>, reusing a group in this batch only for the same test.
Return a JSON object with exactly one key decisions. Each decision has:
candidate_id, relevant, checkable, counterfactual_usable (each yes or no), reason,
checkable_aspect, match, subject, attribute, condition. For an invalid candidate
use match=null. For a valid candidate every text field must be nonempty. Return
one decision per ID. Existing family representatives are frozen."""
IFM_REVISION = digest(MATCH_PROMPT)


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
        if not isinstance(decision, dict):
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
        match = decision.get("match")
        eligible = all(value == "yes" for value in gates)
        if not eligible and ("match" not in decision or match is not None):
            raise TechnicalError(f"Invalid family assignment for infeasible candidate {cid}")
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
    def __init__(self, llm, prompts, trace, max_characters):
        self.llm, self.prompts, self.trace = llm, prompts, trace
        self.max_characters = max_characters
        self.last_call_id = None

    def __call__(self, claim, objective, candidates, families):
        self.last_call_id = None
        system, _ = self.prompts.render("feasibility", verification_objective=objective,
                                        original_claim=claim, candidate_blocks="")
        # Preserve the three gate definitions and replace the old output format.
        system = system.partition("Output exactly one block")[0] + "\n" + MATCH_PROMPT
        user = json.dumps({"claim": claim, "objective": objective, "families": families,
                           "candidates": plain(candidates)}, ensure_ascii=False)
        if len(system) + len(user) > self.max_characters:
            raise TechnicalError("IFM input exceeds configured character limit")
        response = self.llm.call("family", system, user)
        self.last_call_id = response.call_id
        result = json.loads(response.text)
        if not isinstance(result, dict) or set(result) != {"decisions"}:
            raise TechnicalError("Malformed joint IFM response")
        return result["decisions"]
