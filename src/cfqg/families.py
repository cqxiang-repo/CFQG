import json
from .parsers import parse_families
from .objectives import require_prediction


def global_cluster(claim,candidates,evaluations,objective,cfg,llm,prompts,trace):
    require_prediction(objective)
    eligible={e.candidate_id:e for e in evaluations if e.potentially_checkable}
    ordered=[c for c in candidates if c.id in eligible]
    if not ordered:trace.dump("families.json",[]);return []
    chunks=[]
    for candidate in ordered:
        item=eligible[candidate.id]
        chunks.append("[{}]\nTarget: {}\nConditions: {}\n[/{}]".format(candidate.id,item.target,json.dumps(item.conditions),candidate.id))
    system,user=prompts.render("family",verification_objective=objective,original_claim=claim,valid_candidate_blocks="\n".join(chunks))
    if len(system)+len(user)>cfg["family"]["max_input_characters"]:raise ValueError("stage=family: global input too large; no truncation/chunking")
    response=llm.call("family",system,user)
    try:families=parse_families(response.text,[c.id for c in ordered])
    except ValueError as exc:raise ValueError("stage=family call_id={}: {}".format(response.call_id,exc)) from exc
    positions={c.id:i for i,c in enumerate(ordered)}
    for family in families:family.representative_candidate_id=min(family.members,key=positions.__getitem__)
    trace.dump("families.json",families);trace.event("global_family_completed",call_id=response.call_id,families=families)
    return families
