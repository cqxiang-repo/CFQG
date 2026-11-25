from collections import Counter
from .candidate_pool import exact_evaluation_pool


def decomposition_metrics(graph):
    statuses={status:[n.id for n in graph.nodes.values() if n.decomposition_status==status]
              for status in ("completed","failed","skipped_budget")}
    repairs=[r["format_repair"] for r in graph.decompositions.values() if r.get("format_repair",{}).get("attempted")]
    accepted=sum(r["accepted_by_parser"] is True for r in repairs)
    return {"format_repair_attempted_count":len(repairs),"format_repair_accepted_count":accepted,
        "format_repair_rejected_count":len(repairs)-accepted,"decomposition_completed_count":len(statuses["completed"]),
        "decomposition_failed_count":len(statuses["failed"]),
        "decomposition_failed_node_ids":statuses["failed"],
        "decomposition_skipped_budget_count":len(statuses["skipped_budget"]),
        "decomposition_skipped_budget_node_ids":statuses["skipped_budget"],
        "decomposition_errors":[{"node_id":nid,"call_id":graph.decompositions.get(nid,{}).get("call_id"),
            "error":graph.decompositions.get(nid,{}).get("error")} for nid in statuses["failed"]]}


def search_metrics(graph,state,cfg):
    history=state["action_history"];outcomes=Counter(h["outcome"] for h in history)
    raw=graph.candidates(cfg["candidates"]);unique=exact_evaluation_pool(raw)
    return {**decomposition_metrics(graph),"initial_nodes":len(graph.initial_roots),"atomic_attempts":len(history),"accepted_nodes":outcomes["accepted"],
        "no_tail":outcomes["no_tail"],"atomic_failed":outcomes["failed"],"atomic_rejected":outcomes["rejected"],
        "slots_raw":len(graph.slots),"slots_unique":len(unique),
        "decomposition_failures":sum(n.decomposition_status=="failed" for n in graph.nodes.values()),
        "by_relation":dict(Counter(h["action"][1] for h in history)),
        "by_depth":dict(Counter(str(h["source_depth"]) for h in history)),
        "by_graph_depth":dict(Counter(str(h.get("source_graph_depth")) for h in history)),
        "nodes_by_atomic_depth":dict(Counter(str(n.atomic_depth) for n in graph.nodes.values())),
        "nodes_by_graph_depth":dict(Counter(str(len(graph.path(n.id))-1) for n in graph.nodes.values())),
        "first_deep_source_step":next((h["step"] for h in history if h["source_depth"]>0),None)}
