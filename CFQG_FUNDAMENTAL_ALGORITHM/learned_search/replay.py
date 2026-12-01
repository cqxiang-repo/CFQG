"""Re-evaluate historical admitted nodes using the online semantic protocol."""
from copy import deepcopy
from pathlib import Path

from cfqg.graph_store import GraphStore
from cfqg.utils import digest, write_json, write_jsonl

from .contracts import (PREFIX_REPLAY_VERSION, PROJECTION_VERSION, SAMPLE_CONTRACT_VERSION,
                        labels_for, unknown_labels)
from .outputs import csv_rows, report
from .projection import copy_node, project_trace
from .runtime import FAILURES, SemanticSession, attach_local_meter, new_trace, save_semantics


def base_sample(trace, trajectory, item, before, version, dataset_version):
    step = item["historical_step"]
    row = {"sample_id": f"{trajectory.id}:{step}", "claim_id": trace.manifest["claim_id"],
           "claim": trace.manifest["original_claim"], "source_dataset": trajectory.source_dataset,
           "trajectory_id": trajectory.id, "behavior_policy": trajectory.manifest["search_policy"],
           "step": step, "historical_step": step, "projected_step": item["projected_step"],
           "environment_version": version, "dataset_version": dataset_version,
           "sample_contract": SAMPLE_CONTRACT_VERSION,
           "mode": "mock" if trace.manifest["mock"] else "real",
           "lineage": {"kind": "projected_legacy_behavior_graph", "events_sha256": trajectory.events_sha256,
                       "projection_version": PROJECTION_VERSION, "prefix_replay_version": PREFIX_REPLAY_VERSION,
                       "shared_initial_hash": trajectory.manifest.get("shared_initial_hash"),
                       "registry_hash": trajectory.manifest.get("registry_hash"),
                       "archive_experiment_contract": trajectory.manifest.get("experiment_contract")},
           "action": item["action"], "families_before": before, "action_executed": True}
    legacy = trajectory.archived_outcomes.get(step)
    if legacy and legacy.get("local_observed_gain") is not None:
        row["legacy_observed_novelty"] = int(legacy["local_observed_gain"] > 0)
    return row


def replay_trace(trajectory, directory, settings, decomposer, mock, root_cache=None, confirmed=False,
                 *, projection=None):
    if projection is None:
        projection = project_trace(trajectory, settings.registry, settings.data["search"])
    m = trajectory.manifest
    claim = m["original_claim"]
    trace = new_trace(directory, {"claim_id": m["claim_id"], "claim": claim},
                      settings, mock, m["search_policy"])
    trace.cfg = deepcopy(trace.cfg)
    trace.cfg["limits"]["max_logical_calls_per_claim"] = settings.data["replay"]["max_calls"]
    trace.manifest["config"]["limits"]["max_logical_calls_per_claim"] = settings.data["replay"]["max_calls"]
    local = attach_local_meter(trace)
    session = SemanticSession(settings, trace, decomposer, mock, root_cache=root_cache, confirmed=confirmed)
    session.max_fgd = settings.data["replay"]["max_fgd_nodes"]
    graph = GraphStore.from_snapshot(projection.initial)
    trace.dump("projection.json", projection.statistics)
    environment = trace.manifest["learned"]["environment_version"]
    rows, row = [], None
    status, error = "complete", None
    try:
        objective = m["predicted_objective"]
        trace.set_prediction(objective)
        session.observe(claim, objective, graph, list(graph.nodes), 0, None)
        trace.dump("initial_state.json", {"graph": graph.snapshot(), "families": session.state.snapshot()})
        for item in projection.steps:
            step = item["historical_step"]
            before = session.state.compact()
            row = base_sample(trace, trajectory, item, before, environment, settings.data["dataset_version"])
            row["legal_action_pool"] = item["legal_action_pool"]
            row["expansion_outcome"] = item["outcome"]
            node_ids = []
            if item["new_node"] is not None:
                node = copy_node(item["new_node"])
                graph.nodes[node.id] = node
                graph.edges.append(item["edge"])
                node_ids.append(node.id)
            observed = session.observe(claim, objective, graph, node_ids, step, f"A{step}")
            row.update(status="complete", labels=labels_for(before, observed),
                       observed_family_ids=observed, families_after=session.state.snapshot())
            rows.append(row)
            trace.event("replay_step_completed", sample=row)
            save_semantics(trace, graph, session, rows)
            row = None
    except FAILURES as exc:
        status, error = "partial" if rows else "failed", trace.scrub(f"{type(exc).__name__}: {exc}")
        if row is not None:
            row.update(status="technical_unknown", labels=unknown_labels(row["families_before"]),
                       observed_family_ids=None, families_after=session.state.snapshot(), error=error)
            rows.append(row)
    save_semantics(trace, graph, session, rows)
    trace.finish(status, error=error, local_inference=local.totals, replay_of=trajectory.row(),
                 historical_cost_excluded=True, graph_projection=projection.statistics)
    if error and error.startswith("KeyboardInterrupt:"):
        raise KeyboardInterrupt
    return rows, trace.manifest


def replay_batch(trajectories, output, settings, decomposer, mock, confirmed=False):
    rows, summaries, root_cache = [], [], {}
    for trajectory, projection in trajectories:
        path = Path(output) / ("trace_" + digest(trajectory.id)[:16])
        path.mkdir(exist_ok=False)
        data, run = replay_trace(trajectory, path, settings, decomposer, mock, root_cache, confirmed,
                                 projection=projection)
        rows.extend(data)
        summaries.append({"id": trajectory.id, "directory": path.name, "status": run["status"],
                          "samples": len(data), "projected_actions": len(projection.steps), "cost": run["actual_cost"], "error": run["error"]})
        write_jsonl(output / "action_family_outcomes.jsonl", rows)
    comparable = [r for r in rows if "legacy_observed_novelty" in r and r["labels"]["valid_mask"]]
    summary = {"projection_version": PROJECTION_VERSION, "prefix_replay_version": PREFIX_REPLAY_VERSION,
               "sample_contract": SAMPLE_CONTRACT_VERSION, "trajectories": summaries, "rows": len(rows), "mode": "mock" if mock else "real",
               "comparable_legacy_rows": len(comparable),
               "legacy_novelty_agreement_count": sum(r["legacy_observed_novelty"] ==
                                                    r["labels"]["new_family"] for r in comparable)}
    write_json(output / "replay_summary.json", summary)
    csv_rows(output / "replay_summary.csv", summaries)
    report(output / "replay_summary.md", "Prefix replay", summary)
    return summary
