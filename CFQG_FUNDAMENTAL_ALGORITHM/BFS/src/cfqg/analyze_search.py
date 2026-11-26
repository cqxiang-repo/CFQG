"""Read-only batch analysis of recorded trajectories and matched-policy coverage."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path

from .action_outcomes import export_action_outcomes, read_jsonl
from .logging import add_totals
from .metrics import local_observation_stats, technical_integrity
from .analysis_compatibility import analysis_experiment_contract, ANALYSIS_REVISION, OUTCOME_SCHEMA_REVISION
from .schema import CONTRACT_REVISION
from .utils import digest, read_json, write_json, write_jsonl


def write_csv(path, rows, columns):
    with Path(path).open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            cleaned = {}
            for key, value in row.items():
                if isinstance(value, (list, dict)):
                    value = json.dumps(value, ensure_ascii=False)
                if isinstance(value, str) and value.startswith(("=", "+", "-", "@")):
                    value = "'" + value
                cleaned[key] = value
            writer.writerow(cleaned)


def analyze_search(runs, output, source_manifest=None, shared_init_dir=None):
    runs = [Path(run).resolve() for run in runs]
    output = Path(output).resolve()
    if any(output.is_relative_to(run) or run.is_relative_to(output) for run in runs):
        raise ValueError("Analysis output must be separate from the source runs")
    if output.exists() and any(output.iterdir()):
        raise ValueError("Analysis output must be new/empty")
    output.mkdir(parents=True, exist_ok=True)
    sources = read_json(source_manifest) if source_manifest else {}
    sources = sources.get("claim_sources", sources)
    errors, inputs, paths, history_paths = [], set(), {}, set()
    history_cost, policy_cost, shared_cost = {}, {}, {}
    historical_statuses = Counter()
    shared_seen, attempts_seen = {}, {}
    def diagnostic(kind, path, message, fatal=True):
        errors.append({"kind": kind, "run": str(path), "message": str(message), "fatal": fatal})
    for run in runs:
        try:
            batch_path = run / "batch_manifest.json"
            if batch_path.exists():
                batch = read_json(batch_path)
                if batch["contract_revision"] != CONTRACT_REVISION:
                    raise ValueError("Legacy experiment contract cannot be merged")
                inputs.update(batch["selected_claim_ids"])
                for entry in batch.get("history", []):
                    historical_path = (run / entry["attempt_path"]).resolve()
                    if not historical_path.is_relative_to(run):
                        raise ValueError("History path escapes batch directory")
                    if historical_path not in history_paths:
                        history_paths.add(historical_path)
                        historical_statuses[entry["manifest"]["status"]] += 1
                        history_cost = add_totals(history_cost, entry["manifest"].get("totals", {}))
                        for_hash = entry["manifest"].get("shared_initial_hash")
                        if for_hash:
                            shared_seen.setdefault(for_hash, entry["manifest"].get("shared_initial_totals", {}))
                current_ids = []
                for entry in batch["entries"]:
                    path = (run / entry["attempt_path"]).resolve()
                    if not path.is_relative_to(run):
                        raise ValueError("Attempt path escapes batch directory")
                    manifest = read_json(path / "run_manifest.json")
                    if digest(manifest) != digest(entry["manifest"]):
                        raise ValueError("Batch current attempt differs from its saved manifest")
                    paths[path] = manifest
                    current_ids.append(manifest["claim_id"])
                if len(set(current_ids)) != len(current_ids):
                    raise ValueError("Duplicate Claim in batch current view")
                missing = set(batch["selected_claim_ids"]) - set(current_ids)
                if missing:
                    diagnostic("missing_attempts", run, sorted(missing), fatal=False)
            else:
                paths[run] = read_json(run / "run_manifest.json")
                inputs.add(paths[run]["claim_id"])
        except (ValueError, OSError, KeyError, TypeError) as exc:
            diagnostic("input_error", run, exc)
    shared_failures = []
    failed_preparation_cost = {}
    if shared_init_dir:
        shared_manifest = read_json(Path(shared_init_dir) / "manifest.json")
        inputs.update(shared_manifest["claim_ids"])
        shared_failures = [entry["claim_id"] for entry in shared_manifest["entries"]
                           if entry["status"] != "shared_initial_complete"]
        preparation_seen = set()
        for entry in shared_manifest.get("history", []) + shared_manifest["entries"]:
            source_run = Path(entry["source_run"]).resolve()
            if source_run in preparation_seen:
                continue
            preparation_seen.add(source_run)
            prepared = read_json(source_run / "run_manifest.json")
            if entry["status"] == "shared_initial_complete":
                shared_seen.setdefault(entry["state_hash"], prepared.get("totals", {}))
            else:
                failed_preparation_cost = add_totals(failed_preparation_cost, prepared.get("totals", {}))
    all_rows, all_curves, claim_rows, accepted_runs = [], [], [], []
    stat_rows = []
    texts, pool_counts, exposure_steps = {}, Counter(), Counter()
    depth_pool_counts, depth_exposure_steps = Counter(), Counter()
    for index, (path, manifest) in enumerate(sorted(paths.items(), key=lambda item: str(item[0]))):
        policy_cost = add_totals(policy_cost, manifest.get("totals", {}))
        if manifest.get("shared_initial_hash"):
            shared_seen.setdefault(manifest["shared_initial_hash"], manifest.get("shared_initial_totals", {}))
        try:
            if manifest["contract_revision"] != CONTRACT_REVISION:
                raise ValueError("Mixed/legacy experiment contract")
            effective_contract = analysis_experiment_contract(manifest)
            identity = (manifest["claim_id"], manifest["search_policy"], manifest["seed"],
                        effective_contract, path.name)
            data_digest = digest({"manifest": manifest,
                                  "events": (path / "events.jsonl").read_text(encoding="utf-8-sig"),
                                  "graph": read_json(path / ("graph_final.json" if (path / "graph_final.json").exists() else "graph_at_failure.json"))})
            if identity in attempts_seen:
                if attempts_seen[identity] != data_digest:
                    raise ValueError("Same trajectory key has different data")
                continue
            attempts_seen[identity] = data_digest
            if manifest["claim_id"] in texts and texts[manifest["claim_id"]] != manifest["original_claim"]:
                raise ValueError("Claim text changed across trajectories")
            texts[manifest["claim_id"]] = manifest["original_claim"]
            params = manifest.get("experiment_parameters")
            if params is not None and digest(params) != manifest["experiment_contract"]:
                raise ValueError("Experiment parameter fingerprint mismatch")
            derived = output / "attempts" / ("%04d_" % index + digest(str(path))[:12])
            summary = export_action_outcomes(path, output=derived)
            source = sources.get(manifest["claim_id"])
            common = {"attempt_id": path.name, "run_path": str(path),
                      "experiment_contract": effective_contract, "recorded_experiment_contract":manifest["experiment_contract"],
                      "recorded_core_digest":manifest.get("core_code_digest"),
                      "analysis_compatibility_applied":effective_contract != manifest["experiment_contract"], "data_source": source}
            rows = [{**row, **common} for row in read_jsonl(derived / "action_outcomes.jsonl")]
            curves = [{**row, **common} for row in read_jsonl(derived / "search_curve.jsonl")]
            all_rows.extend(rows)
            all_curves.extend(curves)
            claim_rows.append({"claim_id": manifest["claim_id"], "policy": manifest["search_policy"],
                **{key:summary[key] for key in local_observation_stats([])},
                "initial_local_output_complete":summary["initial_local_output_complete"],
                "initial_local_observed_gain":summary["initial_local_observed_gain"],
                "seed": manifest["seed"], "attempt_id": path.name, "status": manifest["status"],
                "data_source": source, "steps": summary["steps"],
                "families_observed": summary["family_count_observed"],
                "new_families_after_step0": summary["new_families_after_step0"],
                "valid_targets_observed": manifest.get("potentially_checkable_count"),
                "reward_complete": summary["reward_complete"],
                "initial_action_count": summary["initial_action_count"],
                "root_action_count": summary["root_action_count"],
                "executed_initial_action_count": summary["executed_initial_action_count"],
                "first_deep_source_step": summary["first_deep_source_step"],
                "actual_calls": manifest.get("totals", {}).get("calls", 0),
                "logical_calls": manifest.get("logical_totals", {}).get("calls", 0),
                "search_logical_tokens": summary["search_logical_cost"]["total_tokens"],
                "search_reported_tokens": summary["search_logical_cost"]["reported_total_tokens"],
                "usage_missing_calls": summary["search_logical_cost"]["usage_missing_calls"],
                "end_to_end_tokens": summary["end_to_end_logical_cost"]["total_tokens"],
                "families_per_thousand_search_tokens": summary["families_per_thousand_search_tokens"],
                "run_path": str(path)})
            accepted_runs.append((manifest, summary, common))
            state_hash = manifest.get("shared_initial_hash")
            if state_hash:
                shared_seen.setdefault(state_hash, manifest.get("shared_initial_totals", {}))
            from .action_outcomes import trace_states
            _, selected, _, final, _, _ = trace_states(path, manifest)
            node_by_id = {n["id"]: n for n in final["graph"]["nodes"]}
            from .graph_store import GraphStore
            final_graph = GraphStore.from_snapshot(final["graph"])
            stat_rows.extend(rows)
            pending_count = summary["uncommitted_action_count"]
            for pending_step,event in sorted(selected.items()):
                if pending_step <= final["step"] or pending_count <= 0:
                    continue
                node_id,relation = event["selected_action"]
                node = final_graph.nodes[node_id]
                # Statistics only: an executed but uncommitted request has no invented outcome/gain row.
                stat_rows.append({"step":pending_step,"action":{"node_id":node_id,"relation":relation},
                    "search_policy":manifest["search_policy"],"data_source":source,"source_node_kind":node.kind,
                    "source_atomic_depth":node.atomic_depth,"source_graph_depth":len(final_graph.path(node_id))-1,
                    "outcome":"uncommitted","local_output_complete":False,"local_observed_gain":None,
                    "reward_complete":False,"marginal_family_gain":None,"marginal_family_gain_observed":None,
                    "valid_candidate_ids":[],"repeated_family_ids_observed":[]})
                pending_count -= 1
            for event in selected.values():
                exposed = set()
                exposed_depths = set()
                for node_id, relation in event["pre_step_action_pool"]:
                    node = node_by_id[node_id]
                    key = (manifest["search_policy"], source, relation, node["kind"])
                    pool_counts[key] += 1
                    exposed.add(key)
                    depth_key = (manifest["search_policy"], source, node["atomic_depth"], len(final_graph.path(node_id))-1)
                    depth_pool_counts[depth_key] += 1
                    exposed_depths.add(depth_key)
                exposure_steps.update(exposed)
                depth_exposure_steps.update(exposed_depths)
            if not summary["reward_complete"]:
                diagnostic("incomplete_outcomes", path,
                           {k: summary[k] for k in ("evaluation_complete", "family_complete", "technical_unknown", "analysis_problems")}, fatal=False)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            failed_status = manifest.get("status") in {"failed", "partial", "budget_exhausted", "initialization_error", "interrupted"}
            diagnostic("trajectory_unavailable" if failed_status else "trajectory_error", path, exc, fatal=not failed_status)
            claim_rows.append({"claim_id":manifest.get("claim_id"), "policy":manifest.get("search_policy"),
                "seed":manifest.get("seed"), "attempt_id":path.name, "status":manifest.get("status", "unavailable"),
                "data_source":sources.get(manifest.get("claim_id")), "steps":manifest.get("atomic_attempts"),
                "reward_complete":False, "families_observed":manifest.get("family_count"),
                **local_observation_stats([],manifest.get("logical_totals",manifest.get("totals",{})).get("calls_by_stage",{}).get("expansion",0)),
                "initial_local_output_complete":None,"initial_local_observed_gain":None,
                "actual_calls":manifest.get("totals",{}).get("calls",0), "run_path":str(path)})
    for totals in shared_seen.values():
        shared_cost = add_totals(shared_cost, totals)
    contracts = {common["experiment_contract"] for _, _, common in accepted_runs}
    if len(contracts) > 1:
        diagnostic("incompatible_experiments", "all", "Models, assets, runtime, budgets or source fingerprints differ")
    paired, groups = [], defaultdict(list)
    for manifest, summary, common in accepted_runs:
        groups[(manifest["claim_id"], manifest["seed"], common["experiment_contract"])].append((manifest, summary))
    for key, group in groups.items():
        policies = [manifest["search_policy"] for manifest, _ in group]
        hashes = {manifest.get("shared_initial_hash") for manifest, _ in group}
        initial_hashes = {manifest.get("initial_graph_hash") for manifest, _ in group}
        if len(hashes) > 1 or len(initial_hashes) > 1:
            diagnostic("shared_start_mismatch", key[0], "Initial state hashes differ")
            continue
        if sorted(policies) != ["bfs", "dfs", "random"]:
            continue
        if None in hashes or not all(summary["reward_complete"] for _, summary in group):
            continue
        objectives = {manifest["predicted_objective"] for manifest, _ in group}
        if len(objectives) != 1:
            diagnostic("objective_mismatch", key[0], "Shared objectives differ")
            continue
        paired.append({"claim_id": key[0], "seed": key[1], "experiment_contract": key[2],
                       "families_observed": {m["search_policy"]: s["family_count_observed"] for m, s in group},
                       "new_families_after_step0": {m["search_policy"]: s["new_families_after_step0"] for m, s in group}})
    def aggregates(keys):
        grouped = defaultdict(list)
        for row in stat_rows:
            if row["action"] is not None:
                grouped[keys(row)].append(row)
        result = []
        for group, rows in sorted(grouped.items(), key=lambda item: str(item[0])):
            complete = [row for row in rows if row["reward_complete"]]
            result.append({**local_observation_stats(rows), "group": group, "attempts": len(rows), "selected_count": len(rows),
                "outcomes": dict(Counter(row["outcome"] for row in rows)),
                "accepted": sum(row["outcome"] == "accepted" for row in rows),
                "no_tail": sum(row["outcome"] == "no_tail" for row in rows),
                "failed": sum(row["outcome"] == "failed" for row in rows),
                "rejected": sum(row["outcome"] == "rejected" for row in rows),
                "valid_targets_observed": sum(len(row["valid_candidate_ids"]) for row in rows),
                "new_families_observed": sum(row["marginal_family_gain_observed"] or 0 for row in rows),
                "complete_steps": len(complete),
                "mean_complete_family_gain": sum(row["marginal_family_gain"] for row in complete) / len(complete) if complete else None,
                "zero_gain_rate_complete_steps": sum(row["marginal_family_gain"] == 0 for row in complete) / len(complete) if complete else None,
                "target_but_repeated_family_steps": sum(bool(row["valid_candidate_ids"]) and bool(row["repeated_family_ids_observed"]) for row in rows)})
        return result
    relations = aggregates(lambda row: (row["search_policy"], row["data_source"], row["action"]["relation"], row["source_node_kind"]))
    # Include relations exposed in a pool even when never selected; no outcome label is invented.
    selected_keys = {tuple(row["group"]) for row in relations}
    for key in set(pool_counts) - selected_keys:
        relations.append({**local_observation_stats([]), "group": key, "attempts": 0, "selected_count": 0, "complete_steps": 0,
                          "mean_complete_family_gain": None, "zero_gain_rate_complete_steps": None})
    for row in relations:
        row["legal_pool_action_occurrences"] = pool_counts[tuple(row["group"])]
        row["legal_pool_steps_exposed"] = exposure_steps[tuple(row["group"])]
    depth = aggregates(lambda row: (row["search_policy"], row["data_source"], row["source_atomic_depth"], row["source_graph_depth"]))
    for row in relations:
        row.update(dict(zip(("policy", "data_source", "relation", "node_kind"), row["group"])))
    for row in depth:
        key = tuple(row["group"])
        row.update(dict(zip(("policy", "data_source", "source_atomic_depth", "source_graph_depth"), key)))
        row.update(legal_pool_action_occurrences=depth_pool_counts[key], legal_pool_steps_exposed=depth_exposure_steps[key])
    summary = {"analysis_revision":ANALYSIS_REVISION,"outcome_schema_revision":OUTCOME_SCHEMA_REVISION,
        "historical_attempt_statuses":dict(historical_statuses),
        "analysis_compatible_core_upgrades":[{"claim_id":m["claim_id"],"policy":m["search_policy"],
             "recorded_core":m["core_code_digest"],"recorded_experiment_contract":m["experiment_contract"],
             "effective_experiment_contract":c["experiment_contract"]} for m,_,c in accepted_runs if c["analysis_compatibility_applied"]],
        "local_observation_semantics":"Local means/zero rates use locally complete executed Actions only. Step0 is separate; uncommitted executed requests are technically incomplete without invented gain labels. Global pairing remains strict.",
        "input_claim_count": len(inputs), "input_claim_ids": sorted(inputs),
        "analyzed_attempts": len(claim_rows), "history_attempts_retained": len(history_paths),
        "statuses": dict(Counter(row["status"] for row in claim_rows)),
        "shared_initial_failure_ids": shared_failures, "paired_claim_count": len(paired),
        "paired_claim_ids": sorted({row["claim_id"] for row in paired}),
        "paired_coverage": len({row["claim_id"] for row in paired}) / len(inputs) if inputs else None,
        "paired_results": paired, "experiment_contracts": sorted(contracts),
        "actual_latest_policy_totals": policy_cost, "actual_history_policy_totals": history_cost,
        "actual_shared_initial_totals_once": shared_cost,
        "actual_failed_preparation_totals":failed_preparation_cost,
        "actual_all_attempts_and_shared_once": add_totals(add_totals(add_totals(policy_cost, history_cost), shared_cost), failed_preparation_cost),
        "comparison_compatible":len(contracts) <= 1 and not any(e["fatal"] for e in errors),
        "errors": len(errors), "fatal_errors": sum(error["fatal"] for error in errors),
        "by_data_source": dict(Counter(row["data_source"] or "unknown" for row in claim_rows)),
        "selection_rule": "Batch entries are the latest attempt view; history is retained only for cost. Explicit attempts are not silently replaced. Ambiguous or incomplete policy triplets are excluded from paired statistics.",
        "interpretation": "Per-run Family IDs are local, not cross-policy gold labels. Curves use final partitions, not independent prefix evaluations. Actual shared initialization cost is counted once; logical trajectory costs are not actual-spend sums."}
    write_jsonl(output / "all_action_outcomes.jsonl", all_rows)
    write_jsonl(output / "all_search_curves.jsonl", all_curves)
    write_jsonl(output / "analysis_errors.jsonl", errors)
    write_json(output / "summary.json", summary)
    claim_columns = list(dict.fromkeys(["claim_id","policy","status","reward_complete",*local_observation_stats([]),"initial_local_output_complete","initial_local_observed_gain",*[key for row in claim_rows for key in row]]))
    write_csv(output / "claim_summary.csv", claim_rows, claim_columns)
    columns = ["group", "policy", "data_source", "relation", "node_kind", "source_atomic_depth", "source_graph_depth", "attempts", "selected_count", "legal_pool_action_occurrences", "legal_pool_steps_exposed",
               "accepted", "no_tail", "failed", "rejected", "valid_targets_observed", "new_families_observed",
               "complete_steps", "mean_complete_family_gain", "zero_gain_rate_complete_steps", "target_but_repeated_family_steps", *local_observation_stats([])]
    write_csv(output / "relation_stats.csv", relations, columns)
    write_csv(output / "depth_stats.csv", depth, columns)
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description="Analyze saved search traces without changing source runs or calling models")
    parser.add_argument("--run", nargs="+", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--source-manifest", help="Claim ID to source map, or claims_split_manifest.json")
    parser.add_argument("--shared-init-dir", help="Include failed shared preparations in coverage counts")
    args = parser.parse_args(argv)
    try:
        summary = analyze_search(args.run, args.output, args.source_manifest, args.shared_init_dir)
        print("Analyzed {}; paired Claims {}; diagnostics {}".format(summary["analyzed_attempts"], summary["paired_claim_count"], summary["errors"]))
        return 1 if summary["fatal_errors"] else 0
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print("[ERROR] " + str(exc))
        return 2
