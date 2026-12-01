"""Read-only recovery of contiguous, observed BFS/DFS/Random search prefixes."""
from collections import Counter
from dataclasses import dataclass, field
from hashlib import sha256
import json
from pathlib import Path, PureWindowsPath

from cfqg.action_outcomes import read_jsonl
from cfqg.admission import hard_admission
from cfqg.costs import cost_view
from cfqg.graph_store import GraphStore
from cfqg.parsers import parse_expansion
from cfqg.shared_initial import state_digest
from cfqg.utils import digest, read_json

from .contracts import PROJECTION_VERSION, TechnicalError
from .projection import project_trace

POLICIES = ("bfs", "dfs", "random")
SOURCE_NAMES = {"rocstories": "rocstories", "share": "share", "msc": "msc",
                "teleantifraud-28k": "teleantifraud"}


@dataclass
class AuditedTrace:
    id: str
    path: Path
    manifest: dict
    source_dataset: str
    initial: dict | None = None
    steps: list[dict] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)
    committed_actions: int = 0
    archived_outcomes: dict = field(default_factory=dict)
    events_sha256: str | None = None

    def row(self):
        m = self.manifest
        return {"trajectory_id": self.id, "claim_id": m["claim_id"],
                "policy": m["search_policy"], "source_dataset": self.source_dataset,
                "archive_status": m.get("status", "missing"),
                "prefix_status": ("failed" if self.initial is None else
                                  "partial" if self.issues or m.get("status") != "search_complete"
                                  else "complete"),
                "committed_actions": self.committed_actions,
                "executed_expansions": m.get("totals", {}).get("calls_by_stage", {}).get("expansion", 0),
                "reliable_actions": len(self.steps),
                "shared_initial_hash": m.get("shared_initial_hash"),
                "registry_hash": m.get("registry_hash"), "contract_revision": m.get("contract_revision"),
                "experiment_contract": m.get("experiment_contract"),
                "core_code_digest": m.get("core_code_digest"),
                "expansion_model": m.get("config", {}).get("model", {}).get("expansion"),
                "expansion_prompt": m.get("prompt_versions", {}).get("expansion"),
                "budget": m.get("budget", {}), "seed": m.get("seed"),
                "events_sha256": self.events_sha256,
                "legacy_technical_reasons": m.get("technical_failure_reasons", []),
                "historical_actual_cost": cost_view(m["totals"]) if "totals" in m else None,
                "issues": self.issues}


def require(condition, message):
    if not condition:
        raise TechnicalError(message)


def event_stream(path):
    """Yield all fully readable records, then flag a corrupt tail at its location."""
    with path.open(encoding="utf-8-sig") as source:
        for number, line in enumerate(source, 1):
            if line.strip():
                try:
                    event = json.loads(line)
                    require(isinstance(event, dict) and "event_type" in event, "Missing event type")
                    yield event
                except (ValueError, TypeError) as exc:
                    raise TechnicalError(f"Invalid event line {number}: {exc}") from exc


def validate_graph(raw, step):
    graph = GraphStore.from_snapshot(raw)
    require(len(graph.nodes) == len(raw["nodes"]) and len(graph.initial_roots) == 1
            and set(graph.initial_roots) <= graph.nodes.keys(), "Invalid nodes or root")
    parents = Counter(e.target_id for e in graph.edges)
    require(not (set(graph.initial_roots) & parents.keys()) and
            all(parents[nid] == 1 for nid in graph.nodes if nid not in graph.initial_roots),
            "Unrooted nodes or unexpected merge in historical graph")
    for e in graph.edges:
        require(e.source_id in graph.nodes and e.target_id in graph.nodes, "Dangling graph edge")
        source, target = graph.nodes[e.source_id], graph.nodes[e.target_id]
        require(e.edge_type in {"atomic", "entity_reference"} and
                e.created_at_step == target.created_at_step <= step and
                source.created_at_step <= target.created_at_step and
                target.atomic_depth == source.atomic_depth + (e.edge_type == "atomic"),
                "Noncausal edge or incorrect depth")
    for nid, n in graph.nodes.items():
        require(n.created_at_step <= step, "Future node in snapshot")
        graph.path(nid)
    slot_ids = {s.id for s in graph.slots}
    require(len(slot_ids) == len(graph.slots) and all(
        s.source_node_id in graph.nodes and
        graph.nodes[s.source_node_id].created_at_step <= s.created_at_step <= step for s in graph.slots),
        "Invalid slot source or creation step")
    return graph


def validate_step(trajectory_path, selection, event, before, registry, budget):
    step = before["step"] + 1
    after = event["state_after"]
    action = tuple(selection["selected_action"])
    require(selection["step"] == event["step"] == after["step"] == step and
            selection["pre_state_step"] == before["step"] and step <= budget["max_expansion_calls"] and
            tuple(event["selected_action"]) == action, "Missing, out-of-order or mismatched action")
    old = validate_graph(before["graph"], step - 1)
    graph = validate_graph(after["graph"], step)
    counts = {tuple(i["action"]): i["count"] for i in before["action_attempt_counts"]}
    legal = registry.legal_actions(old, counts, budget["max_atomic_depth"],
                                  budget["max_attempts_per_action"])
    require(legal == list(map(tuple, selection["pre_step_action_pool"])) and action in legal,
            "Action pool differs from archived Registry/state")
    require(selection["source_path"] == old.path(action[0]) and
            selection["source_atomic_depth"] == old.nodes[action[0]].atomic_depth,
            "Recorded source path or depth differs from causal graph")
    require(selection["attempt_index"] == counts.get(action, 0) + 1,
            "Action attempt index mismatch")
    counts[action] = selection["attempt_index"]
    history = after["action_history"]
    require(len(history) == step and history[:-1] == before["action_history"] and
            tuple(history[-1]["action"]) == action and history[-1]["outcome"] == event["outcome"] and
            counts == {tuple(i["action"]): i["count"] for i in after["action_attempt_counts"]},
            "Inconsistent historical attempt or outcome")
    for field, key in (("nodes", "node_delta"), ("slots", "slot_delta"), ("edges", "edge_delta")):
        prior, current = before["graph"][field], after["graph"][field]
        require(current[:len(prior)] == prior and current[len(prior):] == event[key],
                f"Inconsistent {field} delta")
    require(graph.initial_roots == old.initial_roots, "Initial roots changed mid-search")
    outcome = event["outcome"]
    require(outcome in {"accepted", "no_tail", "rejected"} and not event.get("error"),
            "Expansion technical failure")
    accepted = outcome == "accepted"
    atomic = [e for e in event["edge_delta"] if e["edge_type"] == "atomic"]
    require(event["admission_result"]["accepted"] is accepted and len(atomic) == int(accepted) and
            (accepted or not event["node_delta"]), "Admission does not explain graph delta")
    call_id = event["call_id"]
    require(isinstance(call_id, str) and call_id.startswith("L") and call_id[1:].isdigit(),
            "Invalid Expansion call ID")
    call = read_json(trajectory_path / "calls" / (call_id + ".json"))
    require(call["call_id"] == call_id and call["stage"] == "expansion" and
            call["status"] == "success" and call.get("finished_at") and
            {"raw_response", "response_text", "system_prompt", "user_prompt", "usage"} <= call.keys(),
            "Incomplete Expansion call record")
    parsed = parse_expansion(call["response_text"])
    require(parsed == event["parsed_expansion"] and
            hard_admission(action, parsed, old, registry, budget["max_atomic_depth"])
            == event["admission_result"], "Archived parse or Admission differs")
    require(outcome == ("accepted" if accepted else "no_tail" if parsed.get("no_expansion") else "rejected"),
            "Parsed Expansion conflicts with recorded outcome")
    if accepted:
        edge = atomic[0]
        child = graph.nodes[edge["target_id"]]
        require(edge["source_id"] == action[0] and edge["relation"] == action[1] and
                child.text == parsed["text"] and child.kind == parsed["kind"],
                "Admitted node differs from Expansion response")
    return {"step": step, "action": action, "before": before, "after": after,
            "new_node_ids": [n["id"] for n in event["node_delta"]],
            "outcome": outcome, "selection": selection, "event": event}


def inspect_trace(path, manifest, shared, registry, source_dataset, trajectory_id):
    trace = AuditedTrace(trajectory_id, path, manifest, source_dataset)
    if not (path / "events.jsonl").is_file():
        trace.issues.append("missing_events")
        return trace
    trace.events_sha256 = sha256((path / "events.jsonl").read_bytes()).hexdigest()
    before, selected, stopped = None, None, False
    try:
        trace.archived_outcomes = {r["step"]: r for r in read_jsonl(path / "action_outcomes.jsonl")}
    except (ValueError, OSError, KeyError) as exc:
        trace.issues.append(f"legacy_outcomes: {type(exc).__name__}")
    try:
        for event in event_stream(path / "events.jsonl"):
            kind = event["event_type"]
            if kind == "step_completed":
                trace.committed_actions += 1
            if stopped:
                continue
            try:
                if kind == "initial_state":
                    require(before is None, "Duplicate initial state")
                    before = event["state"]
                    require(before["step"] == 0 and not before["action_history"]
                            and not before["action_attempt_counts"], "Invalid step 0")
                    require(manifest.get("registry_hash") == registry.hash, "Registry hash mismatch")
                    validate_graph(before["graph"], 0)
                    require(digest(before["graph"]) == manifest["initial_graph_hash"],
                            "Initial graph hash mismatch")
                    require(shared and shared["state_hash"] == state_digest(shared)
                            == manifest["shared_initial_hash"] and
                            shared["claim"] == manifest["original_claim"] and
                            shared["graph"] == before["graph"], "Missing or inconsistent shared initialization")
                    trace.initial = before
                elif kind == "action_selected":
                    require(before is not None and selected is None, "Missing initial or prior completed state")
                    selected = event
                elif kind == "step_completed":
                    require(selected is not None, "Missing selected Action")
                    row = validate_step(path, selected, event, before, registry, manifest["budget"])
                    trace.steps.append(row)
                    before, selected = row["after"], None
            except (ValueError, OSError, KeyError, TypeError, AttributeError) as exc:
                trace.issues.append(f"step_{event.get('step', 0)}: {exc}")
                stopped = True
    except (OSError, TechnicalError) as exc:
        trace.issues.append(str(exc))
    if trace.initial is None:
        trace.issues.append("missing_recoverable_initial_state")
    if selected is not None and not stopped:
        trace.issues.append(f"incomplete_action:{selected.get('step')}")
    if (path / "graph_final.json").exists():
        try:
            final = read_json(path / "graph_final.json")
            if not stopped and before != final:
                trace.issues.append("last_event_differs_from_final_snapshot")
        except (ValueError, OSError):
            trace.issues.append("damaged_final_snapshot")
    else:
        trace.issues.append("missing_final_snapshot")
    return trace


def archive_traces(raw, registry):
    raw = Path(raw)
    shared = {}
    for path in sorted((raw / "shared").glob("claims/*/initial_state.json")):
        try:
            state = read_json(path)
            source_path = path.parent / PureWindowsPath(state["source_run"]).name / "calls"
            records = [read_json(f) for f in sorted(source_path.glob("*.json"))]
            stages = {r.get("stage") for r in records if r.get("status") == "success" and
                      {"raw_response", "response_text", "system_prompt", "user_prompt", "usage"} <= r.keys()}
            state["_raw_calls_available"] = {"initialization", "decomposition"} <= stages
            if state["claim_id"] in shared:
                raise TechnicalError("Duplicate shared initial state")
            shared[state["claim_id"]] = state
        except (OSError, KeyError, ValueError):
            continue
    for policy in POLICIES:
        batch = raw / f"{policy}_28"
        index = read_json(batch / "batch_manifest.json")
        for entry in index["entries"]:
            saved = entry["manifest"]
            parts = PureWindowsPath(entry["attempt_path"]).parts
            require("claims" in parts[-3:-2] and ".." not in parts[-3:], "Invalid attempt path")
            path = batch.joinpath(*parts[-3:])
            key = saved["claim_id"]
            start = shared.get(key)
            available = start.pop("_raw_calls_available", None) if start else None
            try:
                manifest = read_json(path / "run_manifest.json")
                if (manifest["claim_id"], manifest["search_policy"]) != (key, policy):
                    raise TechnicalError("Attempt identity mismatch")
            except (OSError, KeyError, ValueError) as exc:
                trace = AuditedTrace(f"{policy}:{key}:{path.name}", path, saved,
                                     SOURCE_NAMES.get(key.rpartition("-")[0].lower(), "unknown"))
                trace.issues.append(f"invalid_run_manifest:{type(exc).__name__}")
            else:
                trace = inspect_trace(path, manifest, start, registry,
                                      SOURCE_NAMES.get(key.rpartition("-")[0].lower(), "unknown"),
                                      f"{policy}:{key}:{path.name}")
            if start is not None:
                start["_raw_calls_available"] = available
            if not available:
                trace.issues.append("shared_raw_calls_missing")
            yield trace


def audit_report(traces, output, registry, search):
    from .outputs import csv_rows, report
    from cfqg.utils import write_json

    rows = [trace.row() for trace in traces]
    total = Counter()
    distribution = {key: Counter() for key in ("removed_nodes_by_reason", "filtered_actions_by_reason",
                    "relations_before", "relations_after", "relation_exposure_before", "relation_exposure_after")}
    for trace, row in zip(traces, rows, strict=True):
        if trace.initial is None:
            row["projection_status"] = "missing_initial"
            continue
        try:
            stats = project_trace(trace, registry, search).statistics
        except TechnicalError as exc:
            row.update(projection_status="technical_failure", projection_error=str(exc))
            continue
        row.update(projection_status="verified", projection=stats,
                   projected_actions=stats["actions_after"], projected_nodes=stats["nodes_after"])
        total.update({key: stats[key] for key in ("initial_nodes_before", "initial_nodes_after",
                                                 "nodes_before", "nodes_after", "actions_before", "actions_after")})
        for key, counter in distribution.items():
            counter.update(stats[key])
    counts = Counter(row["archive_status"] for row in rows)
    problems = Counter(reason.split(":")[0] for row in rows for reason in row["issues"])
    actions, exposures, depths = Counter(), Counter(), Counter()
    source_kinds, legacy_entity_paths = Counter(), 0
    for trace in traces:
        for step in trace.steps:
            actions[step["action"][1]] += 1
            depths[str(step["selection"]["source_atomic_depth"])] += 1
            exposures.update(r for _, r in step["selection"]["pre_step_action_pool"])
            source = next(n for n in step["before"]["graph"]["nodes"] if n["id"] == step["action"][0])
            source_kinds[source["kind"]] += 1
            legacy_entity_paths += any(p.get("edge_type") == "entity_reference"
                                       for p in step["selection"]["source_path"])
    summary = {"claims": len({row["claim_id"] for row in rows}),
               "claims_with_actions": len({row["claim_id"] for row in rows if row["reliable_actions"]}),
               "trajectories": len(rows), "archive_status": dict(counts),
               "prefix_status": dict(Counter(r["prefix_status"] for r in rows)),
               "trajectories_with_actions": sum(bool(r["reliable_actions"]) for r in rows),
               "reliable_actions": sum(row["reliable_actions"] for row in rows),
               "executed_expansions": sum(row["executed_expansions"] for row in rows),
               "committed_actions": sum(row["committed_actions"] for row in rows),
               "known_new_semantic_labels": None,
               "projection": {"version": PROJECTION_VERSION, **dict(total),
                              **{k: dict(v) for k, v in distribution.items()},
                              "statuses": dict(Counter(r["projection_status"] for r in rows)),
                              "claims_with_actions": len({r["claim_id"] for r in rows if r.get("projected_actions")}),
                              "trajectories_with_actions": sum(bool(r.get("projected_actions")) for r in rows),
                              "actions_after_by_policy": {
                                  p: sum(r.get("projected_actions", 0) for r in rows if r["policy"] == p)
                                  for p in POLICIES}},
               "shared_start_mismatches": {
                   cid: sorted(str(h) for h in hashes)
                   for cid in {r["claim_id"] for r in rows}
                   if len(hashes := {r["shared_initial_hash"] for r in rows
                                     if r["claim_id"] == cid and r["shared_initial_hash"]}) > 1
               },
               "environment_signatures": sorted({str(r["experiment_contract"]) for r in rows}),
               "action_relations": dict(actions), "relation_exposure": dict(exposures),
               "action_depths": dict(depths), "source_kinds": dict(source_kinds),
               "legacy_entity_path_actions": legacy_entity_paths,
               "trajectories_by_source": dict(Counter(r["source_dataset"] for r in rows)),
               "archive_status_by_policy": {p: dict(Counter(r["archive_status"] for r in rows if r["policy"] == p))
                                            for p in POLICIES},
               "issues": dict(problems)}
    write_json(output / "trace_audit.json", {"summary": summary, "trajectories": rows})
    csv_rows(output / "trace_audit.csv", rows)
    report(output / "trace_audit.md", "Historical trace audit", summary)
    return summary
