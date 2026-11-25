from .graph_store import path_text


def compact_candidate_context(candidate):
    return "Target: {}\nKnown constraint: {}\nSource: {}\nSemantic anchor: {}\nDiscovery path: {}".format(
        candidate.target,candidate.known_constraint,candidate.epistemic_status,candidate.anchor,
        path_text(candidate.discovery_path))
