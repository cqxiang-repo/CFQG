"""Structural guards only; admission is not semantic validation."""
from .utils import normalize
from .entities import validate_roles


def hard_admission(action,parsed,graph,registry,max_depth):
    result={"accepted":False,"rejection_reason":None,"semantic_status":"rejected"}
    def reject(reason):
        result["rejection_reason"]=reason
        return result
    if parsed.get("no_expansion"):
        result.update(rejection_reason="no_tail",semantic_status="not_applicable")
        return result
    if action[0] not in graph.nodes or action[1] not in registry.by_name:
        return reject("illegal_action")
    source=graph.nodes[action[0]];relation=action[1]
    if not registry.eligible(source,registry.by_name[relation],max_depth):
        return reject("illegal_action")
    if parsed.get("kind") not in registry.target_kinds(relation):
        return reject("target_kind_not_allowed")
    text=parsed.get("text")
    if not isinstance(text,str) or normalize(text) in {"none","null","",normalize(source.text)}:
        return reject("empty_or_identical_tail")
    if parsed["kind"]!="entity":
        try:
            roles=parsed["roles"]
            if set(roles)!={"x","others","semantic_roles"}:
                return reject("invalid_roles")
            validate_roles(text,roles["x"],",".join(roles["others"]) or "none",
                "; ".join(p+"="+r for p,r in roles["semantic_roles"].items()) or "none")
        except (KeyError,TypeError,ValueError,AttributeError):
            return reject("invalid_roles")
    result.update(accepted=True,semantic_status="uncertain")
    return result
