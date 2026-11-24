from .graph_store import path_text


def compact_candidate_context(candidate):
    context="Role: {}\nMeaning: {}\nValue hint: {}\nSource: {}\nDiscovery path: {}".format(
        candidate.role,candidate.meaning,candidate.value_hint or "none",candidate.epistemic_status,path_text(candidate.discovery_path))
    if candidate.source_type=="contrastable_anchor":
        label="claim assertion within source scope, not verified truth" if candidate.epistemic_status=="asserted" else "hypothetical filled value, not a claim fact"
        context+="\nFilled contrast: "+label
    return context
