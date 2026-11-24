from collections import Counter
from .candidate_pool import exact_evaluation_pool


def search_metrics(graph,state,cfg):
    history=state["action_history"];outcomes=Counter(h["outcome"] for h in history)
    raw=graph.candidates(cfg["candidates"]);unique=exact_evaluation_pool(raw)
    return {"initial_nodes":len(graph.initial_roots),"atomic_attempts":len(history),"accepted_nodes":outcomes["accepted"],
        "no_tail":outcomes["no_tail"],"atomic_failed":outcomes["failed"],"atomic_rejected":outcomes["rejected"],
        "slots_raw":len(graph.slots),"slots_unique":sum(c.source_type.endswith("_slot") for c in unique),
        "decomposition_failures":sum(n.decomposition_status=="failed" for n in graph.nodes.values()),
        "by_relation":dict(Counter(h["action"][1] for h in history)),
        "by_depth":dict(Counter(str(h["source_depth"]) for h in history))}
