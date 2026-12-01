"""Read-only run analysis and a separate blind target adjudication exchange."""
from collections import Counter, defaultdict
from pathlib import Path

from cfqg.action_outcomes import read_jsonl
from cfqg.utils import digest, read_json, write_json, write_jsonl

from .outputs import csv_rows, report


def best_effort_ratio(numerator, denominator):
    return numerator / denominator if numerator is not None and denominator else None


def analyze_runs(sources, output, judgments=None):
    rows, curve, blind = [], [], {}
    group_targets = defaultdict(list)
    seen_runs = set()
    for root in sources:
        paths = [root] if (root / "run_manifest.json").is_file() else sorted(
            p.parent for p in root.glob("*/run_manifest.json"))
        if not paths:
            raise ValueError(f"No run manifests under {root}")
        for path in paths:
            if path.resolve() in seen_runs:
                raise ValueError(f"Run supplied more than once: {path}")
            seen_runs.add(path.resolve())
            run = read_json(path / "run_manifest.json")
            cid = run["claim_id"]
            run_key = digest([str(path.resolve()), cid])[:20]
            families = read_json(path / "families.json")
            steps = read_jsonl(path / "steps.jsonl")
            challenges = read_jsonl(path / "challenges.jsonl")
            record = {"run": str(path), "run_key": run_key, "claim_id": cid, "mode": run["learned"]["mode"],
                      "policy": run["search_policy"], "status": run["status"], "stop": run.get("stop_reason"),
                      "search_status": run.get("search_status"), "search_stop": run.get("search_stop_reason"),
                      "generation_status": run.get("generation_status"), "generation_error": run.get("generation_error"),
                      "family_shortfall": run.get("family_shortfall"),
                      "generation_abstentions": run.get("generation_abstention_count"),
                      "generation_failures": run.get("generation_failure_count"),
                      "families_online": len(families), "expansions": run.get("expansion_attempts"),
                      "estimated_api_cost": run["actual_cost"]["estimated_cost"],
                      "api_tokens": run["actual_cost"]["total_tokens"], "api_requests": run["totals"]["api_requests"],
                      "local_inference": run["local_inference"], "wall_seconds": run.get("wall_seconds"),
                      "challenge_status": dict(Counter(c["generation_status"] for c in challenges)),
                      "successful_challenges": run.get("challenge_count")}
            for f in families:
                for target in f["members"]:
                    anon = digest([cid, target["checkable_aspect"], target["subject"], target["attribute"],
                                   target["condition"], target["probe_mode"]])
                    blind.setdefault(anon, {"blind_id": anon, "claim_id": cid, "claim": run["original_claim"],
                         **{k: target[k] for k in ("checkable_aspect", "subject", "attribute",
                                                  "condition", "probe_mode")}})
                    group_targets[run_key].append((anon, target["step"]))
            for step in steps:
                if step["status"] == "complete":
                    curve.append({"run_key": run_key, "claim_id": cid, "step": step["step"],
                        "families_online": len(step["families_after"]), "cumulative_tokens": step["cost_after"]["total_tokens"],
                        "cumulative_api_cost": step["cost_after"]["estimated_cost"]})
            if (path / "initial_state.json").exists():
                initial = read_json(path / "initial_state.json")
                cost = initial.get("cost", {})
                curve.append({"run_key": run_key, "claim_id": cid, "step": 0,
                              "families_online": len(initial["families"]),
                              "cumulative_tokens": cost.get("total_tokens"),
                              "cumulative_api_cost": cost.get("estimated_cost")})
            rows.append(record)
    if len({r["mode"] for r in rows}) != 1:
        raise ValueError("Analyze mock and real runs separately")
    curve.sort(key=lambda p: (p["run_key"], p["step"]))
    coverage = []
    if judgments:
        items = read_jsonl(judgments)
        results = {r["blind_id"]: r for r in items}
        if len(items) != len(results) or results.keys() != blind.keys():
            raise ValueError("Independent judgments must cover each blind target exactly once")
        for row in items:
            if type(row["valid"]) is not bool or (row["valid"] != bool(row.get("family_id"))) or (
                    row["valid"] and not isinstance(row["family_id"], str)):
                raise ValueError("Independent judgment requires valid and an assigned Family ID for valid targets")
        for run in rows:
            counts = {}
            for key, step in group_targets[run["run_key"]]:
                outcome = results[key]
                if outcome["valid"]:
                    fid = outcome["family_id"]
                    counts[fid] = min(counts.get(fid, step), step)
            run["independent_families"] = len(counts)
            tested = {key for key, _ in group_targets[run["run_key"]]}
            run["independent_valid_target_rate"] = (sum(results[key]["valid"] for key in tested) / len(tested)
                                                     if tested else None)
            run["api_cost_per_independent_family"] = best_effort_ratio(run["estimated_api_cost"], len(counts))
            for point in curve:
                if point["run_key"] == run["run_key"]:
                    coverage.append({**point, "families_independent": sum(t <= point["step"]
                                                                          for t in counts.values())})
    write_jsonl(output / "targets_for_blind_review.jsonl", [blind[k] for k in sorted(blind)])
    csv_rows(output / "runs.csv", rows)
    csv_rows(output / "coverage_online.csv", curve)
    csv_rows(output / "coverage_independent.csv", coverage)
    summary = {"total_runs": len(rows), "mode": rows[0]["mode"], "claims": len({r["claim_id"] for r in rows}),
               "statuses": dict(Counter(r["status"] for r in rows)),
               "search_statuses": dict(Counter(r["search_status"] or "legacy_unreported" for r in rows)),
               "generation_statuses": dict(Counter(r["generation_status"] or "legacy_unreported" for r in rows)),
               "blind_targets": len(blind), "independent_judgments": bool(judgments),
               "api_requests": sum(r["api_requests"] for r in rows),
               "total_api_tokens": sum(r["api_tokens"] for r in rows)
               if all(r["api_tokens"] is not None for r in rows) else None}
    write_json(output / "analysis.json", {"summary": summary, "runs": rows})
    report(output / "analysis.md", "CFQG run analysis", summary)
    return summary
