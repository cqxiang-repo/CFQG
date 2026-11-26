"""Retrospective final-partition attribution. This module never calls a model."""
from collections import Counter, defaultdict
from pathlib import Path
import json
from datetime import datetime

from .costs import cost_view, totals_delta, usage_numbers
from .graph_store import GraphStore
from .metrics import local_observation_stats
from .analysis_compatibility import ANALYSIS_REVISION, OUTCOME_SCHEMA_REVISION
from .utils import digest, plain, read_json, write_json, write_jsonl

REWARD_PROTOCOL = "retrospective_final_partition_v1"


def read_jsonl(path, optional=False):
    path = Path(path)
    if not path.exists() and optional:
        return []
    records = []
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise ValueError("Damaged JSONL at {}:{}".format(path, number)) from exc
    return records


def attribute_families(candidates, evaluations, families, *, family_complete):
    by_id = {c["id"]: c for c in candidates}
    evaluated = {e["candidate_id"]: e for e in evaluations}
    if len(by_id) != len(candidates) or len(evaluated) != len(evaluations):
        raise ValueError("Duplicate candidate/evaluation ID")
    if not set(evaluated) <= set(by_id):
        raise ValueError("Unknown evaluation ID")
    valid = {cid for cid, e in evaluated.items() if e["potentially_checkable"]}
    first_step, member_family = {}, {}
    for family in families:
        fid, members = family["id"], family["members"]
        if fid in first_step or not members or not set(members) <= valid:
            raise ValueError("Invalid family membership")
        for cid in members:
            if cid in member_family:
                raise ValueError("Candidate assigned more than once")
            member_family[cid] = fid
        first_step[fid] = min(by_id[c]["discovered_at_step"] for c in members)
    if family_complete and set(member_family) != valid:
        raise ValueError("Incomplete family partition")
    by_step = defaultdict(list)
    for candidate in candidates:
        by_step[candidate["discovered_at_step"]].append(candidate["id"])
    return by_step, evaluated, valid, first_step, member_family


def step_family_metrics(t, by_step, evaluated, valid, first_step, member_family,
                        *, family_complete, evaluation_complete, technical_unknown=False):
    ids = by_step.get(t, [])
    evaluated_ids = [cid for cid in ids if cid in evaluated]
    valid_ids = [cid for cid in ids if cid in valid]
    unknown = [cid for cid in ids if cid not in evaluated]
    unassigned = [cid for cid in valid_ids if cid not in member_family]
    contributed = {member_family[cid] for cid in valid_ids if cid in member_family}
    new = sorted(fid for fid in contributed if first_step[fid] == t)
    repeated = sorted(fid for fid in contributed if first_step[fid] < t)
    observed = sum(step <= t for step in first_step.values())
    complete = family_complete and evaluation_complete and not unknown and not unassigned and not technical_unknown
    return {"new_candidate_ids": ids, "evaluated_candidate_ids": evaluated_ids,
            "valid_candidate_ids": valid_ids, "unevaluated_candidate_ids": unknown,
            "unassigned_valid_candidate_ids": unassigned, "new_family_ids_observed": new,
            "repeated_family_ids_observed": repeated, "marginal_family_gain_observed": len(new),
            "cumulative_family_count_observed": observed, "reward_complete": bool(complete),
            "marginal_family_gain": len(new) if complete else None,
            "cumulative_family_count": observed if complete else None}


def trace_states(directory, manifest):
    directory = Path(directory)
    events = read_jsonl(directory / "events.jsonl", optional=True)
    origin = directory
    lineage = manifest
    seen = {directory.resolve()}
    while not any(e["event_type"] == "initial_state" for e in events) and lineage.get("source_run"):
        origin = Path(lineage["source_run"])
        if origin.resolve() in seen:
            raise ValueError("Cyclic search provenance")
        seen.add(origin.resolve())
        events = read_jsonl(origin / "events.jsonl")
        lineage = read_json(origin / "run_manifest.json")
    problems = []
    if (directory / "graph_final.json").exists():
        final = read_json(directory / "graph_final.json")
    else:
        complete_states = [event["state"] if event["event_type"] == "initial_state" else event["state_after"]
                           for event in events if event["event_type"] in {"initial_state", "step_completed"}]
        if not complete_states:
            raise ValueError("No completed search state is available")
        final = complete_states[-1]
        problems.append("missing_final_state_incomplete_run")
    selected, completed, states = {}, {}, {}
    for event in events:
        kind = event["event_type"]
        if kind == "initial_state":
            if 0 in states:
                raise ValueError("Duplicate initial_state event")
            states[0] = event["state"]
        elif kind in {"action_selected", "step_completed"}:
            t = event["step"]
            if t > final["step"] and origin != directory:
                continue
            target = selected if kind == "action_selected" else completed
            if t in target:
                raise ValueError("Duplicate action/step event")
            target[t] = event
            if kind == "step_completed":
                states[t] = event["state_after"]
    if sorted(states) != list(range(final["step"] + 1)):
        raise ValueError("Missing or nonconsecutive search states")
    for t in range(1, final["step"] + 1):
        if t not in selected or selected[t]["selected_action"] != completed[t]["selected_action"]:
            raise ValueError("Selected/completed action mismatch")
        state = states[t]
        if state["step"] != t or len(state["action_history"]) != t:
            raise ValueError("Invalid search step/history")
        if state["action_history"][-1]["action"] != selected[t]["selected_action"]:
            raise ValueError("History/selection action mismatch")
        if selected[t]["selected_action"] not in selected[t]["pre_step_action_pool"]:
            raise ValueError("Selected action was not legal")
    if states[final["step"]] != final:
        problems.append("final_state_differs_from_last_complete_step")
    if set(selected) != set(completed):
        problems.append("incomplete_selected_step")
    return states, selected, completed, final, origin, problems


def export_action_outcomes(directory, trace=None, output=None):
    directory = Path(directory)
    output = Path(output) if output is not None else directory
    manifest = trace.manifest if trace is not None else read_json(directory / "run_manifest.json")
    states, selected, completed, final, origin, problems = trace_states(directory, manifest)
    candidates = read_jsonl(directory / "candidates.jsonl", optional=True)
    raw = read_jsonl(directory / "candidates_raw.jsonl", optional=True)
    if not (directory / "candidates.jsonl").exists():
        graph = GraphStore.from_snapshot(final["graph"])
        raw = plain(graph.candidates(manifest["config"]["candidates"]))
        from .candidate_pool import exact_evaluation_pool
        candidates = plain(exact_evaluation_pool(graph.candidates(manifest["config"]["candidates"])))
    evaluations = read_jsonl(directory / "feasibility.jsonl", optional=True)
    families = read_json(directory / "families.json") if (directory / "families.json").exists() else []
    family_state = read_json(directory / "family_state.json") if (directory / "family_state.json").exists() else None
    valid_ids = {e["candidate_id"] for e in evaluations if e["potentially_checkable"]}
    family_complete = bool(family_state is not None and len(family_state["processed_candidate_ids"]) == len(valid_ids)
                           and set(family_state["processed_candidate_ids"]) == valid_ids
                           and family_state["families"] == families)
    by_step, evaluated, valid, first_step, member_family = attribute_families(
        candidates, evaluations, families, family_complete=family_complete)
    if any(c["discovered_at_step"] > final["step"] for c in candidates):
        raise ValueError("Candidate discovered after the last complete step")
    evaluation_complete = set(evaluated) == {c["id"] for c in candidates}
    nodes = final["graph"]["nodes"]
    technical_unknown = bool(problems or manifest.get("action_outcomes_error") or manifest.get("completion_evidence_error") or any(n["decomposition_status"] in {"failed", "skipped_budget", "pending"} for n in nodes)
                             or any(h["outcome"] == "failed" or h.get("outcome_incomplete") for h in final["action_history"]))
    graph = GraphStore.from_snapshot(final["graph"])
    rows, curves = [], []
    raw_by_step = defaultdict(list)
    for candidate in raw:
        raw_by_step[candidate["discovered_at_step"]].append(candidate["id"])
    all_candidates = {c["id"]: c for c in candidates}
    for t, state in sorted(states.items()):
        problem_start = len(problems)
        before = states.get(t - 1, {"graph": {"nodes": [], "slots": [], "edges": []},
                                    "cumulative_totals": {}, "logical_cumulative_totals": {}})
        old_nodes = {n["id"] for n in before["graph"]["nodes"]}
        old_slots = {s["id"] for s in before["graph"]["slots"]}
        new_nodes = [n["id"] for n in state["graph"]["nodes"] if n["id"] not in old_nodes]
        new_slots = [s["id"] for s in state["graph"]["slots"] if s["id"] not in old_slots]
        history = state["action_history"][-1] if t else {}
        action = selected[t]["selected_action"] if t else None
        source = graph.nodes[action[0]] if action else None
        logical = state.get("logical_cumulative_totals", state["cumulative_totals"])
        previous_logical = before.get("logical_cumulative_totals", before["cumulative_totals"])
        logical_delta = totals_delta(logical, previous_logical)
        actual_delta = totals_delta(state["cumulative_totals"], before["cumulative_totals"])
        if origin != directory:
            actual_delta = {}
        cost = cost_view(logical_delta)
        call_ids = ([history.get("expansion_call_id", history.get("call_id"))]
                    + history.get("decomposition_call_ids", [])) if t else []
        call_ids = [cid for cid in call_ids if cid]
        call_root = origin
        if not t:
            if manifest.get("shared_initial_source"):
                call_root = Path(manifest["shared_initial_source"])
            call_ids = [p.stem for p in sorted((call_root / "calls").glob("*.json"))
                        if read_json(p).get("stage") in {"initialization", "decomposition"}
                        and int(p.stem[1:]) <= logical_delta.get("calls", 0)]
        records = []
        for cid in call_ids:
            path = call_root / "calls" / (cid + ".json")
            if not path.exists():
                problems.append("missing_call:" + cid)
                continue
            record = read_json(path)
            if record.get("call_id") != cid:
                raise ValueError("Call filename/ID mismatch")
            if record.get("status") not in {"success","failed"} or not record.get("finished_at"):
                problems.append("unfinished_call:"+cid)
            expected_stage = "expansion" if t and cid == history.get("expansion_call_id",history.get("call_id")) else "decomposition" if t else None
            if expected_stage and record.get("stage") != expected_stage:
                problems.append("call_stage_mismatch:"+cid)
            required = {"usage", "raw_response", "response_text", "system_prompt", "user_prompt"}
            if not required <= set(record):
                problems.append("call_record_incomplete:"+cid)
            records.append(record)
        if len(call_ids) != len(set(call_ids)):
            raise ValueError("Duplicate call ID in a search step")
        if len(call_ids) != logical_delta.get("calls", 0) or len(records) != len(call_ids):
            problems.append("call_delta_mismatch:step_" + str(t))
        elif records:
            amounts = [usage_numbers(record.get("usage")) for record in records]
            if (sum(x["total_tokens"] for x in amounts) != logical_delta.get("total_tokens", 0)
                    or sum(not x["complete"] for x in amounts) != logical_delta.get("usage_missing_calls", 0)):
                problems.append("usage_delta_mismatch:step_" + str(t))
        if t:
            started = selected[t].get("timestamp")
            finished = completed[t].get("timestamp")
        else:
            started = min((r.get("started_at") for r in records if r.get("started_at")), default=None)
            finished = max((r.get("finished_at") for r in records if r.get("finished_at")), default=None)
        wall_clock = (datetime.fromisoformat(finished) - datetime.fromisoformat(started)).total_seconds() if started and finished else None
        cost["wall_clock_seconds"] = wall_clock
        for stage in ("expansion", "decomposition"):
            amounts = [usage_numbers(r.get("usage")) for r in records if r["stage"] == stage]
            cost[stage + "_tokens"] = sum(x["total_tokens"] for x in amounts) if all(x["complete"] for x in amounts) else None
        row = {"claim_id": manifest["claim_id"], "search_policy": manifest["search_policy"],
               "seed": manifest["seed"], "step": t,
               "action": {"node_id": action[0], "relation": action[1]} if action else None,
               "source_text": source.text if source else None,
               "source_node_kind": source.kind if source else None,
               "source_atomic_depth": source.atomic_depth if source else None,
               "source_graph_depth": len(graph.path(source.id)) - 1 if source else None,
               "source_path": graph.path(source.id) if source else [],
               "legal_action_count": len(selected[t]["pre_step_action_pool"]) if t else None,
               "tie_pool_size": len(selected[t].get("tie_pool", [])) if t else None,
               "frontier_order": selected[t].get("frontier_order") if t else None,
               "outcome": completed[t]["outcome"] if t else "initial_decomposition",
               "reason": history.get("reason"), "new_node_ids": new_nodes,
               "new_atomic_node_ids": [e["target_id"] for e in state["graph"]["edges"]
                                       if e["edge_type"] == "atomic" and e["created_at_step"] == t],
               "new_slot_ids": new_slots, "new_raw_candidate_ids": raw_by_step[t],
               "expansion_call_id": history.get("expansion_call_id", history.get("call_id")),
               "decomposition_call_ids": history.get("decomposition_call_ids", []),
               "cost": cost, "actual_cost": cost_view(actual_delta),
               "reward_protocol": REWARD_PROTOCOL, "shared_initial_cost": bool(t == 0 and manifest.get("shared_initial_hash")),
               **step_family_metrics(t, by_step, evaluated, valid, first_step, member_family,
                                     family_complete=family_complete, evaluation_complete=evaluation_complete,
                                     technical_unknown=technical_unknown)}
        branch = set()
        for candidate in candidates:
            if set(new_nodes) & {part["node_id"] for part in candidate["discovery_path"]}:
                fid = member_family.get(candidate["id"])
                if fid and first_step[fid] >= t:
                    branch.add(fid)
        row["branch_first_family_ids_observed"] = sorted(branch)
        row["branch_future_unknown"] = True
        if t:
            event = completed[t]
            if history.get("outcome") != row["outcome"]:
                problems.append("history_outcome_mismatch:step_"+str(t))
            if "created_node_ids" in history and set(history["created_node_ids"]) != set(new_nodes):
                problems.append("node_delta_mismatch:step_"+str(t))
            if "created_slot_ids" in history and set(history["created_slot_ids"]) != set(new_slots):
                problems.append("slot_delta_mismatch:step_"+str(t))
            if (row["outcome"] == "accepted") != bool(row["new_atomic_node_ids"]):
                problems.append("admission_delta_mismatch:step_"+str(t))
            if event.get("admission_result",{}).get("accepted") is not (row["outcome"] == "accepted"):
                problems.append("admission_outcome_mismatch:step_"+str(t))
        step_candidates = [c for c in raw if c["discovered_at_step"] == t]
        recorded_slots = {sid for candidate in step_candidates for sid in candidate.get("source_slot_ids", [])}
        if recorded_slots != set(new_slots):
            problems.append("candidate_slot_delta_mismatch:step_"+str(t))
        local_problems = problems[problem_start:]
        row["local_output_complete"] = bool(not local_problems and not history.get("outcome_incomplete")
            and row["outcome"] in {"accepted", "no_tail", "rejected", "initial_decomposition"}
            and all(graph.nodes[n].decomposition_status not in {"failed", "skipped_budget", "pending"} for n in new_nodes)
            and not row["unevaluated_candidate_ids"] and not row["unassigned_valid_candidate_ids"])
        row["local_observed_gain"] = row["marginal_family_gain_observed"] if row["local_output_complete"] else None
        row["action_technical_failure"] = not row["local_output_complete"]
        row["local_observation_problems"] = local_problems
        row["outcome_schema_revision"] = OUTCOME_SCHEMA_REVISION
        row["analysis_revision"] = ANALYSIS_REVISION
        rows.append(row)
        prefix_ids = {cid for step, ids in by_step.items() if step <= t for cid in ids}
        cumulative = cost_view(logical)
        curves.append({"claim_id": manifest["claim_id"], "search_policy": manifest["search_policy"],
            "seed": manifest["seed"], "step": t, "expansion_attempts": t,
            "accepted_atomic_nodes": sum(e["edge_type"] == "atomic" for e in state["graph"]["edges"]),
            "raw_candidates": sum(len(ids) for step, ids in raw_by_step.items() if step <= t),
            "unique_candidates": len(prefix_ids), "valid_targets_observed": len(prefix_ids & valid),
            "unevaluated_count": len(prefix_ids - set(evaluated)),
            "unassigned_valid_count": len((prefix_ids & valid) - set(member_family)),
            "cumulative_family_count_observed": row["cumulative_family_count_observed"],
            "cumulative_family_count": row["cumulative_family_count"], "reward_complete": row["reward_complete"],
            "search_logical_calls": cumulative["llm_calls"], "search_logical_tokens": cumulative["total_tokens"],
            "search_logical_reported_tokens": cumulative["reported_total_tokens"],
            "usage_missing_calls": cumulative["usage_missing_calls"], "carried_forward": False,
            "reward_protocol": REWARD_PROTOCOL})
    if problems:
        technical_unknown = True
        for row in rows:
            row.update(reward_complete=False, marginal_family_gain=None, cumulative_family_count=None)
        for curve in curves:
            curve.update(reward_complete=False, cumulative_family_count=None)
    search_totals = final.get("logical_cumulative_totals", final["cumulative_totals"])
    token_total = cost_view(search_totals)["total_tokens"]
    initial_pool = selected.get(1, {}).get("pre_step_action_pool", [])
    initial_nodes = {n["id"] for n in states[0]["graph"]["nodes"]}
    root_ids = set(final["graph"]["initial_roots"])
    logical_run_totals = trace.logical_totals() if trace is not None else manifest.get("logical_totals", manifest.get("totals", {}))
    executed_count = max(final["step"], logical_run_totals.get("calls_by_stage", {}).get("expansion", 0))
    local_stats = local_observation_stats(rows, executed_count)
    summary = {**local_stats, "recorded_action_steps":final["step"],
        "uncommitted_action_count":max(0,executed_count-final["step"]),
        "initial_local_output_complete":rows[0]["local_output_complete"],
        "initial_local_observed_gain":rows[0]["local_observed_gain"],
        "analysis_revision":ANALYSIS_REVISION, "outcome_schema_revision":OUTCOME_SCHEMA_REVISION,
        "local_gain_interpretation":"Observed final-partition gain conditional on this step's complete outputs; not missing-data ground truth. Step0 is separate; uncommitted executed Actions count as technically incomplete, with no invented gain labels.",
        "claim_id": manifest["claim_id"], "search_policy": manifest["search_policy"],
        "steps": final["step"], "family_count_observed": len(first_step),
        "new_families_after_step0": sum(step > 0 for step in first_step.values()),
        "evaluation_complete": evaluation_complete, "family_complete": family_complete,
        "technical_unknown": technical_unknown, "reward_complete": all(row["reward_complete"] for row in rows),
        "unevaluated_candidate_ids": sorted(set(all_candidates) - set(evaluated)),
        "unassigned_valid_candidate_ids": sorted(valid - set(member_family)),
        "initial_action_count": len(initial_pool), "root_action_count": sum(a[0] in root_ids for a in initial_pool),
        "executed_initial_action_count": sum(e["selected_action"][0] in initial_nodes for e in selected.values()),
        "first_deep_source_step": next((r["step"] for r in rows if (r["source_atomic_depth"] or 0) > 0), None),
        "nodes_by_atomic_depth": dict(Counter(str(n["atomic_depth"]) for n in nodes)),
        "nodes_by_graph_depth": dict(Counter(str(len(graph.path(n["id"])) - 1) for n in nodes)),
        "search_logical_cost": cost_view(search_totals),
        "end_to_end_actual_cost": cost_view(trace.totals if trace is not None else manifest.get("totals", {})),
        "end_to_end_logical_cost": cost_view(trace.logical_totals() if trace is not None else manifest.get("logical_totals", manifest.get("totals", {}))),
        "families_per_thousand_search_tokens": 1000 * len(first_step) / token_total if token_total else None,
        "analysis_problems": sorted(set(problems)), "reward_protocol": REWARD_PROTOCOL,
        "interpretation": "Observed retrospective model partition; unselected actions have no labels. Branch contributions overlap and must not be summed. Missing targets can alter partitions; observed counts are not mathematical lower bounds."}
    write_jsonl(output / "action_outcomes.jsonl", rows)
    write_jsonl(output / "search_curve.jsonl", curves)
    write_json(output / "family_first_discovery.json", [{"family_id": fid, "first_step": step,
                "members": next(f["members"] for f in families if f["id"] == fid)} for fid, step in first_step.items()])
    write_json(output / "action_outcomes_summary.json", summary)
    return summary
