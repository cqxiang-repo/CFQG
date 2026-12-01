"""Re-evaluate historical admitted nodes using the online semantic protocol."""
from copy import deepcopy
from pathlib import Path

from cfqg.graph_store import GraphStore
from cfqg.utils import digest, write_json, write_jsonl

from .contracts import (PREFIX_REPLAY_VERSION, PROJECTION_VERSION, SAMPLE_CONTRACT_VERSION,
                        labels_for, unknown_labels)
from .outputs import csv_rows, report
from .projection import copy_node, project_trace
from .replay_progress import ReplayProgress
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
                 *, projection=None, progress=None):
    if projection is None:
        projection = project_trace(trajectory, settings.registry, settings.data["search"])
    m = trajectory.manifest
    claim = m["original_claim"]
    trace = new_trace(directory, {"claim_id": m["claim_id"], "claim": claim},
                      settings, mock, m["search_policy"])
    trace.cfg = deepcopy(trace.cfg)
    trace.cfg["limits"]["max_logical_calls_per_claim"] = settings.data["replay"]["max_calls"]
    trace.manifest["config"]["limits"]["max_logical_calls_per_claim"] = settings.data["replay"]["max_calls"]
    local = attach_local_meter(trace, progress.event if progress else None)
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
        if progress:
            progress.note("初始化：从归档起点建立已知核对点（Family）")
        session.observe(claim, objective, graph, list(graph.nodes), 0, None)
        trace.dump("initial_state.json", {"graph": graph.snapshot(), "families": session.state.snapshot()})
        if progress:
            progress.note(f"初始化完成，已有 {len(session.state.families)} 个 Family")
        for item in projection.steps:
            step = item["historical_step"]
            before = session.state.compact()
            row = base_sample(trace, trajectory, item, before, environment, settings.data["dataset_version"])
            row["legal_action_pool"] = item["legal_action_pool"]
            row["expansion_outcome"] = item["outcome"]
            if progress:
                progress.note(f"步骤 {item['projected_step']}/{len(projection.steps)}（历史第 {step} 步）"
                              f"：重放 {item['action']['relation']}，沿用归档动作结果")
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
            if progress:
                labels = row["labels"]
                novelty = "有" if labels["new_family"] else "无"
                progress.note(f"已保存第 {len(rows)} 条可训练样本，新核对点：{novelty}，"
                              f"重复已知 Family：{sum(labels['overlap'])} 个")
            row = None
    except FAILURES as exc:
        status = "interrupted" if isinstance(exc, KeyboardInterrupt) else "partial" if rows else "failed"
        error = trace.scrub(f"{type(exc).__name__}: {exc}")
        if row is not None:
            row.update(status="technical_unknown", labels=unknown_labels(row["families_before"]),
                       observed_family_ids=None, families_after=session.state.snapshot(), error=error)
            rows.append(row)
    finally:
        if progress:
            progress.end_wait()
    save_semantics(trace, graph, session, rows)
    trace.finish(status, error=error, local_inference=local.totals, replay_of=trajectory.row(),
                 historical_cost_excluded=True, graph_projection=projection.statistics)
    return rows, trace.manifest


def replay_batch(trajectories, output, settings, decomposer, mock, confirmed=False, *, show_progress=False):
    rows, summaries, root_cache = [], [], {}
    valid_rows = 0
    for index, (trajectory, projection) in enumerate(trajectories, 1):
        path = Path(output) / ("trace_" + digest(trajectory.id)[:16])
        path.mkdir(exist_ok=False)
        progress = ReplayProgress(index, len(trajectories), settings.baseline["model"], mock) if show_progress else None
        if progress:
            stats = projection.statistics
            progress.note(f"{trajectory.id}，历史动作 {stats['actions_before']} 个，"
                          f"保留 {stats['actions_after']} 个，过滤 {len(projection.skipped_steps)} 个")
        data, run = replay_trace(trajectory, path, settings, decomposer, mock, root_cache, confirmed,
                                 projection=projection, progress=progress)
        rows.extend(data)
        valid = sum(r["labels"]["valid_mask"] is True for r in data)
        valid_rows += valid
        summaries.append({"id": trajectory.id, "directory": path.name, "status": run["status"],
                          "samples": len(data), "valid_samples": valid, "unknown_samples": len(data) - valid,
                          "projected_actions": len(projection.steps), "cost": run["actual_cost"], "error": run["error"]})
        write_jsonl(output / "action_family_outcomes.jsonl", rows)
        if progress:
            status = {"complete": "完成", "failed": "失败", "partial": "部分完成", "interrupted": "已中断"}
            progress.note(f"{status[run['status']]}，本条可训练标签 {valid} 条，未知 {len(data) - valid} 条；"
                          f"本批累计可训练标签 {valid_rows} 条")
            if run["error"] and run["status"] != "interrupted":
                progress.note(f"停止原因：{' '.join(run['error'].split())[:220]}")
        if run["status"] == "interrupted":
            break
    comparable = [r for r in rows if "legacy_observed_novelty" in r and r["labels"]["valid_mask"]]
    statuses = {s["status"] for s in summaries}
    status = ("interrupted" if "interrupted" in statuses else "complete" if statuses == {"complete"}
              else "partial" if valid_rows else "failed")
    summary = {"projection_version": PROJECTION_VERSION, "prefix_replay_version": PREFIX_REPLAY_VERSION,
               "sample_contract": SAMPLE_CONTRACT_VERSION, "status": status, "trajectories": summaries,
               "requested_trajectories": len(trajectories), "rows": len(rows), "valid_rows": valid_rows,
               "unknown_rows": len(rows) - valid_rows, "mode": "mock" if mock else "real",
               "comparable_legacy_rows": len(comparable),
               "legacy_novelty_agreement_count": sum(r["legacy_observed_novelty"] ==
                                                    r["labels"]["new_family"] for r in comparable)}
    write_json(output / "replay_summary.json", summary)
    csv_rows(output / "replay_summary.csv", summaries)
    report(output / "replay_summary.md", "Prefix replay", summary)
    if show_progress:
        ending = "已中断" if status == "interrupted" else "已结束"
        print(f"[Replay] {ending}，处理了 {len(summaries)}/{len(trajectories)} 条轨迹，"
              f"可训练标签 {valid_rows} 条，未知 {summary['unknown_rows']} 条。报告：{output / 'replay_summary.json'}",
              flush=True)
    return summary
