from collections import Counter
from .candidate_pool import exact_evaluation_pool


def decomposition_metrics(graph):
    statuses={status:[n.id for n in graph.nodes.values() if n.decomposition_status==status]
              for status in ("completed","failed","skipped_budget","pending")}
    repairs=[r["format_repair"] for r in graph.decompositions.values() if r.get("format_repair",{}).get("attempted")]
    accepted=sum(r["accepted_by_parser"] is True for r in repairs)
    return {"format_repair_attempted_count":len(repairs),"format_repair_accepted_count":accepted,
        "format_repair_rejected_count":len(repairs)-accepted,"decomposition_completed_count":len(statuses["completed"]),
        "decomposition_failed_count":len(statuses["failed"]),
        "decomposition_failed_node_ids":statuses["failed"],
        "decomposition_pending_count":len(statuses["pending"]),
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


RETRYABLE_STATUSES = {"failed", "partial", "interrupted", "initialization_error", "budget_exhausted"}
PRESERVED_ERROR_STATUSES = {"interrupted", "initialization_error", "budget_exhausted"}


def technical_integrity(manifest):
    """One technical-completeness definition for status, retry and reporting.

    Reward size and normal NONE/rejection/early stop are not failure signals.
    Missing provider token usage is a cost uncertainty, not a search failure.
    """
    reasons, stages = [], []
    def issue(reason, stage):
        reasons.append(reason)
        if stage not in stages:
            stages.append(stage)
    if manifest.get("atomic_failed", 0):
        issue("expansion_technical_failure", "expansion")
    if manifest.get("decomposition_failed_count", 0):
        issue("decomposition_failed", "decomposition")
    if manifest.get("decomposition_skipped_budget_count", 0) or manifest.get("decomposition_pending_count", 0):
        issue("decomposition_incomplete", "decomposition")
    expected = manifest.get("candidate_count")
    if expected is None:
        exact = manifest.get("config", {}).get("candidates", {}).get("exact_evaluation_dedup", True)
        expected = manifest.get("slots_unique" if exact else "slots_raw")
    evaluated = manifest.get("feasibility_evaluated")
    evaluation_complete = manifest.get("feasibility_complete")
    if evaluation_complete is None:
        evaluation_complete = (expected is not None and evaluated == expected
                               and not manifest.get("feasibility_failed_ids")
                               and not manifest.get("feasibility_failed_count", 0))
    if not evaluation_complete:
        issue("feasibility_incomplete", "feasibility")
    if manifest.get("family_complete") is not True:
        issue("family_incomplete", "family")
    if (manifest.get("action_outcomes_error") or manifest.get("action_outcomes_complete") is not True
            or manifest.get("action_outcomes_problems")):
        issue("action_outcomes_incomplete", "action_outcomes")
    return {"technical_complete":not reasons, "technical_failure_reasons":reasons,
            "technical_failure_stages":stages}


def search_only_status(manifest):
    integrity = technical_integrity(manifest)
    if manifest.get("status") in PRESERVED_ERROR_STATUSES:
        status = manifest["status"]
    elif not integrity["technical_complete"]:
        usable = (manifest.get("family_count") or manifest.get("feasibility_evaluated") or 0) > 0
        status = "partial" if usable else "failed"
    elif not manifest.get("candidate_count", manifest.get("slots_unique", 0)):
        status = "no_candidate_slots"
    elif not manifest.get("family_count"):
        status = "no_feasible_family"
    else:
        status = "search_complete"
    return {**integrity, "status":status}


def retryable_claim(manifest):
    if manifest.get("status") in RETRYABLE_STATUSES:
        return True
    search_only = manifest.get("generation_enabled") is False or manifest.get("config", {}).get("generation", {}).get("enabled") is False
    return search_only and not technical_integrity(manifest)["technical_complete"]


def local_observation_stats(rows, executed_count=None):
    """Expansion Actions only; step0 is reported separately by the exporter."""
    actions = [row for row in rows if row.get("step", 0) > 0 and row.get("action") is not None]
    local = [row for row in actions if row.get("local_output_complete") is True
             and row.get("local_observed_gain") is not None]
    count = max(len(actions), executed_count or 0)
    failures = count - len(local)
    return {"executed_action_count":count, "local_complete_steps":len(local),
        "local_complete_rate":len(local)/count if count else None,
        "mean_local_observed_gain":sum(row["local_observed_gain"] for row in local)/len(local) if local else None,
        "local_zero_gain_rate":sum(row["local_observed_gain"] == 0 for row in local)/len(local) if local else None,
        "technical_failure_count":failures, "technical_failure_rate":failures/count if count else None}
