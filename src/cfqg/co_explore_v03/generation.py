"""Shared candidate packing and final challenge admission."""
from collections import defaultdict, deque
import re

from cfqg.utils import normalize
from .model import pack
from .schema import Generation


def ordered_targets(targets):
    groups = defaultdict(deque)
    for target in targets.values():
        groups[(tuple(target["semantic_refs"]), target["origin"])].append(target)
    while groups:
        for key in list(groups):
            yield groups[key].popleft()
            if not groups[key]:
                del groups[key]


def generate(config, trace, ledger, state):
    admitted, omitted = [], []
    within_input = False
    data = {"claim": state.claim["original_claim"], "max_challenges": config.output.max_challenges,
            "targets": admitted}
    call = pack(config, "generation", Generation, data)
    for item in ordered_targets(state.targets):
        target = {k: v for k, v in item.items()
                  if k not in {"created_step", "provenance", "condition_ids", "source_path_id"}}
        target["conditions"] = [state.conditions[c]["text"] for c in item["condition_ids"]]
        admitted.append(target)
        candidate = pack(config, "generation", Generation, data)
        fits_input = candidate.input_tokens <= config.budget.generation_max_input
        within_input |= fits_input
        if fits_input and ledger.can(candidate):
            call = candidate
        else:
            omitted.append(admitted.pop()["id"])
    if omitted:
        trace.event("input_truncated", stage="generation", omitted_target_ids=omitted)
    if not admitted:
        status = "generation_budget_exhausted" if within_input else "input_budget"
        trace.event("generation_committed", challenges=[], rejected=[], status=status)
        return [], status
    draft, _, status = ledger.ask(call, Generation)
    if not draft:
        trace.event("generation_committed", challenges=[], rejected=[], status=status)
        return [], f"generation_{status}"

    eligible = {item["id"] for item in admitted}
    used, rejected, challenges, rejected_ids = set(), [], [], set()
    invalid = False
    for item in draft.challenges:
        try:
            if item.target_id not in eligible or item.target_id in used:
                raise ValueError("unknown, omitted or repeated target")
            if len(challenges) >= config.output.max_challenges:
                raise ValueError("challenge cap exceeded")
            target = state.targets[item.target_id]
            if item.mode != target["construction_mode"]:
                raise ValueError("construction mode changed")
            inherited = [state.conditions[c]["text"] for c in target["condition_ids"]]
            conditions = list(dict.fromkeys([*inherited, *item.usage_conditions]))
            if item.mode == "private_template":
                utterance_slots = re.findall(r"【([^【】]+)】", item.utterance)
                premise_slots = re.findall(r"【([^【】]+)】", item.false_premise)
                markers_valid = all(text.count("【") == text.count("】") == 1
                                    for text in (item.utterance, item.false_premise))
                if (not markers_valid or len(utterance_slots) != 1 or utterance_slots != premise_slots
                        or item.model_reference_fact is not None
                        or item.truth_status != "requires_user_confirmation"):
                    raise ValueError("invalid private template or truth metadata")
                confirmation = (
                    "使用前，由核验者 B 确认填入的信息在适用情境中为假。"
                    if re.search(r"[\u3400-\u9fff]", state.claim["original_claim"])
                    else "Before using this template, verifier B must confirm that the filled value is false in the applicable situation."
                )
                conditions = list(dict.fromkeys([*conditions, confirmation]))
            elif (item.truth_status != "model_assumed_false" or not item.model_reference_fact
                  or not conditions or re.search(r"[【】]", item.utterance + item.false_premise)
                  or normalize(item.false_premise) == normalize(item.model_reference_fact)):
                raise ValueError("domain challenge needs a distinct concrete scoped rule and model-assumed status")
            challenges.append(dict(item.model_dump(), id=f"Q{len(challenges) + 1}",
                                   usage_conditions=conditions))
            used.add(item.target_id)
        except ValueError as exc:
            invalid = True
            trace.reject("generation", exc, target_id=item.target_id)
    for item in draft.rejected:
        if item.target_id not in eligible or item.target_id in used or item.target_id in rejected_ids:
            invalid = True
            trace.reject("generation", "invalid rejected target ID", target_id=item.target_id)
            continue
        rejected.append(item.model_dump())
        rejected_ids.add(item.target_id)
    rejected.extend({"target_id": target_id, "reason": "not selected"}
                    for target_id in sorted(eligible - used - rejected_ids))
    for item in rejected:
        state.targets[item["target_id"]]["generation_reason"] = item["reason"]
    for target_id in omitted:
        state.targets[target_id]["generation_reason"] = "generation input truncated"
    status = "generation_complete" if challenges else "generation_invalid" if invalid else "no_valid_challenges"
    trace.event("generation_committed", challenges=challenges, rejected=rejected, status=status)
    return challenges, status
