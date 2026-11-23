"""Descriptive candidate-source contributions; shared requests are not causal ablation gains."""
from collections import Counter
import json
from .schema import SOURCE_TYPES
from .utils import read_json


def request_cost(records, pricing):
    totals = {"calls": len(records), "failed_calls": 0, "input_tokens": 0, "output_tokens": 0,
              "usage_missing_calls": 0, "estimated_cost": None}
    for record in records:
        totals["failed_calls"] += record["status"] == "failed"
        usage = record.get("usage")
        if not isinstance(usage, dict) or not any(k in usage for k in ("prompt_tokens", "input_tokens")):
            totals["usage_missing_calls"] += 1
            continue
        try:
            inp = int(usage.get("prompt_tokens", usage.get("input_tokens", 0)) or 0)
            out = int(usage.get("completion_tokens", usage.get("output_tokens", 0)) or 0)
            if min(inp, out) < 0:
                raise ValueError("negative usage")
        except (ValueError, TypeError, OverflowError):
            totals["usage_missing_calls"] += 1
            continue
        totals["input_tokens"] += inp
        totals["output_tokens"] += out
    priced = pricing["input_per_million"] or pricing["output_per_million"]
    if priced and not totals["usage_missing_calls"]:
        totals["estimated_cost"] = (totals["input_tokens"] * pricing["input_per_million"] +
                                    totals["output_tokens"] * pricing["output_per_million"]) / 1_000_000
    return totals


def source_contributions(raw_candidates, candidates, evaluations, families, challenges, trace):
    raw_counts = Counter(c.source_type for c in raw_candidates)
    by_id = {c.id: c for c in candidates}
    by_eval = {e.candidate_id: e for e in evaluations}
    records = {p.stem: read_json(p) for p in (trace.directory / "calls").glob("*.json")}
    events_path = trace.directory / "events.jsonl"
    events = [json.loads(line) for line in events_path.read_text(encoding="utf-8").splitlines() if line.strip()] if events_path.exists() else []
    types = sorted(set(SOURCE_TYPES) | set(raw_counts) | {c.source_type for c in candidates})
    result = {}
    for source in types:
        ids = {c.id for c in candidates if c.source_type == source}
        checkable = sum(by_eval[cid].potentially_checkable for cid in ids)
        successful = [c for c in challenges if c.candidate_id in ids and c.format_success and c.generation_status == "success"]
        generation_ids = {c.call_id for c in challenges if c.candidate_id in ids and c.call_id}
        shared_batches = []
        for event in events:
            if event["event_type"] not in {"feasibility_batch_completed", "feasibility_batch_failed"}:
                continue
            batch_ids = set(event["candidate_ids"])
            if batch_ids & ids:
                call_id = event.get("call_id")
                batch_sources = sorted({by_id[cid].source_type for cid in batch_ids if cid in by_id})
                shared_batches.append({"call_id": call_id, "candidate_ids": event["candidate_ids"],
                    "source_types": batch_sources, "shared_across_sources": len(batch_sources) > 1,
                    "cost": request_cost([records[call_id]] if call_id in records else [], trace.cfg["pricing"])})
        result[source] = {
            "raw_candidate_count": raw_counts[source], "unique_candidate_count": len(ids),
            "duplicate_candidate_count": raw_counts[source] - len(ids),
            "potentially_checkable_count": checkable,
            "potentially_checkable_rate": checkable / len(ids) if ids else None,
            "conditionally_valid_count": sum(by_eval[cid].conditionally_valid for cid in ids),
            "potentially_discriminative_count": None, "empirically_discriminative_count": None,
            "discovered_family_count": sum(bool(ids & set(f.members)) for f in families),
            "selected_family_count": len({c.family_id for c in successful}),
            "successful_challenges": len(successful),
            "format_generation_failure_count": sum(c.generation_status == "failed" for c in challenges if c.candidate_id in ids),
            "selected_candidate_count": len({c.candidate_id for c in successful}),
            "selected_target_count": len({c.target_id for c in successful}),
            "generation_call_ids": sorted(generation_ids),
            "generation_cost": request_cost([records[cid] for cid in generation_ids if cid in records], trace.cfg["pricing"]),
            "feasibility_batches_touching_source": shared_batches,
        }
    upstream = [r for r in records.values() if r["stage"] in {"initialization", "expansion", "decomposition"}]
    return {"by_source_type": result, "new_shared_upstream_cost": request_cost(upstream, trace.cfg["pricing"]),
            "interpretation": "Checkability is conditional, not discriminability. Family contributions may overlap across sources; shared feasibility batches must not be summed across sources. Upstream search/decomposition cost is shared, not a causal per-source effect. Use include_source_types ablations for source comparisons.",
            "cost_scope": "New requests in this attempt only; reused/cache/historical costs remain in their source manifests."}
