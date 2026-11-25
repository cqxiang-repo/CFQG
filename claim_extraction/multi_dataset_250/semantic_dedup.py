"""Optional local embedding discovery + explicit equivalence review + quota exports.

No API calls. Finalization and reserve recovery need only the standard library.
Original generation files are never overwritten. Cross-source duplicates are
reported, not removed; within-source selection is greedy against RETAINED rows.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from importlib.metadata import version
from pathlib import Path

from adapters import DEFAULT_DATASETS, LOADERS, digest, dumps, text_key
from llm import atomic_json
from pipeline import exclusive_lock, write_jsonl

REVIEW_PROMPT = """Do these two claims describe the same substantive A-to-B commitment
up to paraphrase or translation? Preserve participant direction, negation,
modality, action completion state, event type and meaningful constraints.
Do not mark claims as duplicates merely because they share a broad category
or predicate. If uncertain, keep both (DISTINCT). The source is scenario
material; compare the constructed Claims, not whether their sources agree.
For each candidate pair output JSONL:
{"pair_id":"copy input pair_id","decision":"DUPLICATE or DISTINCT","reason":"brief reason"}
Keep the pair_id exactly. Do not return an UNREVIEWED row as a decision.
"""


def read_jsonl(path):
    if not path.exists():
        return []
    rows = []
    with path.open(encoding="utf-8-sig") as handle:
        for number, line in enumerate(handle, 1):
            if line.strip():
                value = json.loads(line)
                if not isinstance(value, dict):
                    raise ValueError(f"Expected object: {path}:{number}")
                rows.append(value)
    return rows


def load_pool(run_dir, datasets):
    """Recover every audited KEEP, including reserves hidden by export's quota."""
    pool = []
    for dataset in datasets:
        directory = run_dir / dataset
        sources = read_jsonl(directory / "sources.jsonl")
        calls = sorted((directory / "calls").glob("*.json"))
        if sources and calls:
            manifest_path = directory / "manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
            results = {"constructor": {}, "auditor": {}}
            for path in calls:
                event = json.loads(path.read_text(encoding="utf-8"))
                if event.get("status") == "success" and event.get("stage") in results:
                    for row in event["records"]:
                        results[event["stage"]][row["id"]] = row
            rows = []
            for source in sources:
                uid = source["source_unit_id"]
                constructed = results["constructor"].get(uid)
                audit = results["auditor"].get(uid)
                if constructed and constructed.get("eligible") is True and audit and audit.get("decision") == "KEEP":
                    rows.append({"claim_id": uid, "claim": constructed["claim"],
                        "source_dataset": source["source_dataset"], "source_group_id": source["source_group_id"],
                        "source_unit_id": uid, "source_key": source["source_key"],
                        "source_files": source["source_files"], "metadata": {
                            **source["metadata"], "construction_protocol": manifest.get("construction_protocol", "legacy_unspecified"),
                            "source_is_verified_claim_memory": False},
                        "construction": constructed, "audit": audit})
        else:
            rows = read_jsonl(directory / "claims.full.jsonl")
        if not rows:
            raise ValueError(f"No audited Claims for {dataset} under {run_dir}; generate Claims first")
        seen = set()
        for row in rows:
            if not isinstance(row.get("claim_id"), str) or not isinstance(row.get("claim"), str) or not text_key(row["claim"]):
                raise ValueError(f"Invalid Claim in {directory}")
            if row["claim_id"] in seen:
                raise ValueError(f"Repeated Claim ID in {directory}")
            seen.add(row["claim_id"])
            pool.append({**row, "dataset": dataset})
    all_ids = [row["claim_id"] for row in pool]
    if len(all_ids) != len(set(all_ids)):
        raise ValueError("Claim IDs must be unique across the selected datasets")
    return pool


def pair_id(a, b):
    # Claims, not just IDs: old decisions cannot silently apply to changed texts.
    return digest(dumps(sorted([(a["claim_id"], a["claim"]), (b["claim_id"], b["claim"])])))[:32]


def make_pair(a, b, similarity):
    return {"pair_id": pair_id(a, b), "id1": a["claim_id"], "id2": b["claim_id"],
            "dataset1": a["dataset"], "dataset2": b["dataset"], "claim1": a["claim"], "claim2": b["claim"],
            "similarity": float(similarity), "scope": "within_dataset" if a["dataset"] == b["dataset"] else "cross_dataset"}


def find_pairs(rows, vectors, threshold):
    """Normalized cosine candidates only; never infer equivalence from similarity."""
    if not 0 <= threshold <= 1 or len(vectors) != len(rows):
        raise ValueError("Invalid cosine threshold or embedding row count")
    normalized = []
    dimensions = None
    for vector in vectors:
        vector = [float(x) for x in vector]
        norm = math.sqrt(sum(x * x for x in vector))
        if not vector or not all(math.isfinite(x) for x in vector) or not math.isfinite(norm) or norm == 0:
            raise ValueError("Embeddings must be finite nonzero vectors")
        if dimensions is not None and len(vector) != dimensions:
            raise ValueError("Embedding dimensions differ")
        dimensions = len(vector)
        normalized.append([x / norm for x in vector])
    if not rows:
        return []
    try:
        import numpy as np
    except ImportError:
        # Small synthetic tests/finalization stay usable without optional dependencies.
        np = None
    result = []
    if np is not None:
        matrix = np.asarray(normalized, dtype=np.float32)
        scores = matrix @ matrix.T
    for i, a in enumerate(rows):
        for j in range(i + 1, len(rows)):
            score = float(scores[i, j]) if np is not None else sum(x * y for x, y in zip(normalized[i], normalized[j]))
            if score >= threshold or text_key(a["claim"]) == text_key(rows[j]["claim"]):
                result.append(make_pair(a, rows[j], min(1.0, max(-1.0, score))))
    return result


def embed(rows, model_name, revision=None, local_only=False, device="cpu", batch_size=32):
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError:
        raise RuntimeError("Optional embedding dependency missing: python -m pip install -r requirements-semantic.txt") from None
    model = SentenceTransformer(model_name, revision=revision, device=device, local_files_only=local_only)
    vectors = model.encode([r["claim"] for r in rows], batch_size=batch_size,
                           normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=True)
    first = model._first_module()
    resolved = getattr(getattr(getattr(first, "auto_model", None), "config", None), "_commit_hash", None)
    metadata = {"model": model_name, "requested_revision": revision, "resolved_revision": resolved,
                "sentence_transformers_version": version("sentence-transformers"), "numpy_version": version("numpy"),
                "local_files_only": local_only, "device": device, "dimensions": int(vectors.shape[1]),
                "max_seq_length": model.max_seq_length}
    return vectors, metadata


def save_snapshot(run_dir, rows, pairs, embedding, threshold, output_dir=None):
    settings = {"embedding": embedding, "threshold": threshold, "cross_dataset_policy": "report_only"}
    snapshot_hash = digest(dumps({"pool": rows, "candidates": pairs, "settings": settings,
                                  "implementation": digest(Path(__file__).read_text(encoding="utf-8"))}))
    directory = output_dir or run_dir / "semantic_dedup" / snapshot_hash[:16]
    with exclusive_lock(directory):
        path = directory / "snapshot.json"
        if path.exists():
            previous = json.loads(path.read_text(encoding="utf-8"))
            if previous["signature"] != snapshot_hash:
                raise ValueError("Different semantic snapshot already exists; use a new --output-dir")
        write_jsonl(directory / "pool.jsonl", rows)
        write_jsonl(directory / "semantic_candidates.jsonl", pairs)
        write_jsonl(directory / "semantic_review_queue.jsonl", ({**p, "decision": "UNREVIEWED"} for p in pairs))
        if not (directory / "semantic_decisions.jsonl").exists():
            write_jsonl(directory / "semantic_decisions.jsonl", [])
        (directory / "review_prompt.txt").write_text(REVIEW_PROMPT, encoding="utf-8")
        atomic_json(path, {"signature": snapshot_hash, "run_dir": str(run_dir), **settings,
            "datasets": list(dict.fromkeys(r["dataset"] for r in rows)), "claims": len(rows),
            "candidate_pairs": len(pairs), "pool_sha256": digest(dumps(rows)),
            "candidates_sha256": digest(dumps(pairs)),
            "note": "Similarity is candidate recall, not an equivalence decision. Threshold is uncalibrated."})
    return directory


def read_decisions(path, pairs):
    allowed = {p["pair_id"] for p in pairs}
    decisions = {}
    for row in read_jsonl(path):
        pid, decision = row.get("pair_id"), row.get("decision")
        if not isinstance(pid, str) or pid not in allowed:
            raise ValueError("Unknown/stale pair_id in decisions; use this snapshot's review queue")
        if decision not in ("DUPLICATE", "DISTINCT"):
            raise ValueError("Decisions must be DUPLICATE or DISTINCT; UNREVIEWED is not a decision")
        if pid in decisions and decisions[pid]["decision"] != decision:
            raise ValueError("Conflicting equivalence decisions for the same pair")
        decisions[pid] = row
    return decisions


def select_claims(rows, pairs, decisions, target):
    """Greedy against retained rows only; never take connected components."""
    if target <= 0:
        raise ValueError("target must be positive")
    pair_lookup = {frozenset((p["id1"], p["id2"])): p for p in pairs}
    kept, removed = {}, []
    for row in rows:
        bucket = kept.setdefault(row["dataset"], [])
        duplicate = None
        for earlier in bucket:
            if row.get("source_group_id", row["claim_id"]) == earlier.get("source_group_id", earlier["claim_id"]):
                duplicate = (earlier, "same_source_group", None)
                break
            if text_key(row["claim"]) == text_key(earlier["claim"]):
                duplicate = (earlier, "normalized_literal", None)
                break
            pair = pair_lookup.get(frozenset((row["claim_id"], earlier["claim_id"])))
            if pair and decisions.get(pair["pair_id"], {}).get("decision") == "DUPLICATE":
                duplicate = (earlier, "reviewed_equivalent", pair["pair_id"])
                break
        if duplicate:
            earlier, reason, pid = duplicate
            removed.append({"dataset": row["dataset"], "removed_id": row["claim_id"],
                "kept_id": earlier["claim_id"], "reason": reason, "pair_id": pid})
        else:
            bucket.append(row)
    selected = {dataset: bucket[:target] for dataset, bucket in kept.items()}
    selected_ids = {r["claim_id"] for bucket in selected.values() for r in bucket}
    active_pairs = [p for p in pairs if p["id1"] in selected_ids and p["id2"] in selected_ids]
    pending = [p for p in active_pairs if p["scope"] == "within_dataset" and p["pair_id"] not in decisions
               and text_key(p["claim1"]) != text_key(p["claim2"])]
    cross = [{**p, "decision": decisions.get(p["pair_id"], {}).get("decision", "UNREVIEWED")} for p in active_pairs
             if p["scope"] == "cross_dataset"]
    shortfall = {ds: max(0, target - len(bucket)) for ds, bucket in selected.items()}
    status = "review_required" if pending else "insufficient_sources" if any(shortfall.values()) else "complete"
    return selected, removed, pending, cross, {"status": status, "complete": status == "complete",
        "target_per_dataset": target, "selected_counts": {ds: len(bucket) for ds, bucket in selected.items()},
        "available_after_dedup": {ds: len(bucket) for ds, bucket in kept.items()}, "shortfall": shortfall,
        "candidate_pairs": len(pairs), "reviewed_pairs": len(decisions), "removed": len(removed),
        "reviewed_duplicate_pairs": sum(d["decision"] == "DUPLICATE" for d in decisions.values()),
        "removal_counts": dict(Counter(r["reason"] for r in removed)),
        "pending_selected_within_dataset": len(pending), "cross_dataset_policy": "report_only",
        "cross_selected_pairs": len(cross), "cross_reviewed_duplicate_pairs": sum(p["decision"] == "DUPLICATE" for p in cross),
        "cross_unreviewed_pairs": sum(p["decision"] == "UNREVIEWED" for p in cross),
        "verification_basis_counts": {ds: dict(Counter(r.get("construction", {}).get("verification_basis_type", "unknown")
            for r in bucket)) for ds, bucket in selected.items()}}


def finalize(snapshot_dir, decisions_path=None, target=250):
    manifest = json.loads((snapshot_dir / "snapshot.json").read_text(encoding="utf-8"))
    rows = read_jsonl(snapshot_dir / "pool.jsonl")
    pairs = read_jsonl(snapshot_dir / "semantic_candidates.jsonl")
    if digest(dumps(rows)) != manifest["pool_sha256"] or digest(dumps(pairs)) != manifest["candidates_sha256"]:
        raise ValueError("Snapshot pool/candidates changed; create a new discovery snapshot")
    decisions = read_decisions(decisions_path or snapshot_dir / "semantic_decisions.jsonl", pairs)
    selected, removed, pending, cross, summary = select_claims(rows, pairs, decisions, target)
    result_key = digest(dumps({"snapshot": manifest["signature"], "decisions": decisions, "target": target}))[:16]
    destination = snapshot_dir / "finalizations" / result_key
    with exclusive_lock(destination):
        suffix = "" if summary["complete"] else ".partial"
        combined, active_files = [], {}
        for dataset, bucket in selected.items():
            filename = f"{dataset}/claims.dedup{suffix}.jsonl"
            write_jsonl(destination / filename, ({"claim_id": r["claim_id"], "claim": r["claim"]} for r in bucket))
            write_jsonl(destination / dataset / f"claims.dedup{suffix}.full.jsonl", bucket)
            active_files[dataset] = filename
            combined.extend({"claim_id": r["claim_id"], "claim": r["claim"]} for r in bucket)
        write_jsonl(destination / f"all.claims.dedup{suffix}.jsonl", combined)
        write_jsonl(destination / "removed.jsonl", removed)
        write_jsonl(destination / "pending_review.jsonl", pending)
        write_jsonl(destination / "cross_dataset_report.jsonl", cross)
        write_jsonl(destination / "semantic_decisions.jsonl", [decisions[p] for p in sorted(decisions)])
        summary.update(snapshot=manifest["signature"], embedding=manifest["embedding"], threshold=manifest["threshold"],
            output_dir=str(destination), active_claims_files=active_files,
            active_combined_file=f"all.claims.dedup{suffix}.jsonl",
            note="Increase generation --target and --resume for a shortfall, then discover a NEW snapshot. Original generation outputs are unchanged.")
        atomic_json(destination / "dedup_summary.json", summary)
    with exclusive_lock(snapshot_dir):
        atomic_json(snapshot_dir / "dedup_summary.json", summary)
    return summary


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    discover = commands.add_parser("discover", help="Local embedding candidate discovery; no API calls")
    discover.add_argument("--run-dir", required=True, type=Path)
    discover.add_argument("--datasets", nargs="+", choices=list(LOADERS), default=list(DEFAULT_DATASETS))
    discover.add_argument("--model", default="BAAI/bge-m3")
    discover.add_argument("--revision", help="Pin a model commit/version for repeatability")
    discover.add_argument("--threshold", type=float, default=0.85)
    discover.add_argument("--device", default="cpu")
    discover.add_argument("--batch-size", type=int, default=32)
    discover.add_argument("--local-files-only", action="store_true")
    discover.add_argument("--output-dir", type=Path)
    final = commands.add_parser("finalize", help="Apply explicit reviews; standard library only")
    final.add_argument("--snapshot", required=True, type=Path)
    final.add_argument("--decisions", type=Path)
    final.add_argument("--target", type=int, default=250)
    args = parser.parse_args(argv)
    if args.command == "discover":
        if not math.isfinite(args.threshold) or not 0 <= args.threshold <= 1 or args.batch_size <= 0:
            raise ValueError("threshold must be 0..1 and batch-size must be positive")
        run_dir = args.run_dir.resolve()
        rows = load_pool(run_dir, list(dict.fromkeys(args.datasets)))
        vectors, metadata = embed(rows, args.model, args.revision, args.local_files_only, args.device, args.batch_size)
        pairs = find_pairs(rows, vectors, args.threshold)
        snapshot = save_snapshot(run_dir, rows, pairs, metadata, args.threshold, args.output_dir.resolve() if args.output_dir else None)
        print(f"{len(rows)} audited Claims, {len(pairs)} candidate pairs -> {snapshot}")
        print("Review semantic_review_queue.jsonl using review_prompt.txt; save pair_id/decision records to semantic_decisions.jsonl.")
        return 0
    summary = finalize(args.snapshot.resolve(), args.decisions.resolve() if args.decisions else None, args.target)
    print(dumps(summary))
    return 0 if summary["complete"] else 3 if summary["status"] == "review_required" else 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
