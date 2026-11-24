"""Hard sanity guards only; accepted tails still need independent semantic review."""
import re
from .utils import normalize
from .entities import participant_present


def hard_admission(action,parsed,graph,registry,max_depth):
    result={"accepted":False,"rejection_reason":None,"semantic_status":"rejected"}
    if parsed.get("no_expansion"):
        result.update(rejection_reason="no_tail",semantic_status="not_applicable");return result
    source=graph.nodes[action[0]];relation=action[1]
    def reject(reason):result["rejection_reason"]=reason;return result
    if not registry.eligible(source,registry.by_name[relation],max_depth):return reject("illegal_action")
    if parsed["kind"] not in registry.target_kinds(relation):return reject("target_kind_not_allowed")
    if normalize(parsed["text"]) in {"none","null","",normalize(source.text)}:return reject("empty_or_identical_tail")
    affected=parsed.get("affected_participant","none")
    requires=registry.by_name[relation]["requires"]
    social=(relation.startswith("x") or relation.startswith("o")) and "x" in requires
    if social:
        expected=source.roles["others"] if relation.startswith("o") else [source.roles["x"]]
        if affected not in expected or not participant_present(parsed["text"],affected):return reject("affected_participant_mismatch")
        if parsed.get("roles",{}).get("x") not in {"none",affected}:return reject("tail_actor_mismatch")
    elif affected!="none":return reject("non_social_affected_participant")
    text=parsed["text"]
    if relation in {"xWant","oWant","Desires"} and not re.search(r"\b(?:want(?:s|ed)?|wish(?:es|ed)?|desire[ds]?|hope[ds]?|longs|like)\b",text,re.I):return reject("desire_replaced_by_completed_action")
    if relation=="NotDesires" and not re.search(r"\b(?:dislike[ds]?|hate[ds]?|avoid(?:ed|s)?|not want)\b",text,re.I):return reject("missing_aversion")
    if relation=="xIntent" and not re.search(r"\b(?:intend|intended|intends|plan|planned|plans|aim|aimed|purpose)\b",text,re.I):return reject("missing_intention")
    if relation in {"xReact","oReact"} and re.search(r"\b(?:sent|messaged|called|climbed|gave)\b",text,re.I):return reject("reaction_replaced_by_action")
    if relation=="HasSubEvent" and re.search(r"\b(?:afterwards|later|next day)\b",text,re.I):return reject("independent_later_event")
    result.update(accepted=True,semantic_status="uncertain")
    return result
