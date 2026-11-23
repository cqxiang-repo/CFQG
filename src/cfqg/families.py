from .parsers import parse_families
from .target_context import json_context


def global_cluster(claim, candidates, evaluations, cfg, llm, prompts, trace, objective="identity"):
    evaluations = {e.candidate_id: e for e in evaluations}
    valid = [c for c in candidates if evaluations[c.id].potentially_checkable]
    if not valid:
        trace.dump("families.json", [])
        return []
    blocks = "\n".join(f"[{c.id}]\ncandidate: {c.text}\naspect: {evaluations[c.id].checkable_aspect}\n[/{c.id}]" for c in valid)
    if cfg.get("protocol_version") == "objective_v2":
        blocks = "\n".join(f"[{c.id}]\ncandidate: {c.text}\ntarget_context: {json_context({"evaluation":evaluations[c.id],"candidate":c})}\n[/{c.id}]" for c in valid)
    system, user = prompts.render("family", original_claim=claim, valid_candidate_blocks=blocks, verification_objective=objective)
    if len(system) + len(user) > cfg["family"]["max_input_characters"]:
        trace.event("family_failed", reason="batch_too_large", input_characters=len(system) + len(user))
        raise ValueError("batch_too_large: global Family input exceeds configured max_input_characters; no silent chunking")
    response = llm.call("family", system, user)
    normalizations = []
    families = parse_families(response.text, [c.id for c in valid], normalizations)
    if normalizations:
        trace.event("family_order_normalized", call_id=response.call_id, normalizations=normalizations, raw_response_preserved=True)
    for family in families:
        family.objective = objective
        family.applicability_conditions = list(dict.fromkeys(condition for cid in family.members for condition in evaluations[cid].applicability_conditions))
    trace.dump("families.json", families)
    trace.event("global_family_completed", call_id=response.call_id, families=families)
    return families
