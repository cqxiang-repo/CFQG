"""Independent report-only cross-source retrieval. Never changes acceptance."""
import json

from adapters import text_key
from embedding import VectorCache
from llm import atomic_json
from semantic_dedup import find_pairs, make_pair


def report(output, bundle, datasets, encoder, settings):
    rows, vectors, encoding = [], [], {}
    for dataset in datasets:
        path = output / dataset / "claims.full.jsonl"
        if not path.exists():
            continue
        bucket = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        if encoder:
            cache = VectorCache(output / dataset / "vectors", encoder)
            cache.ensure([r["claim"] for r in bucket])
            vectors.extend(cache.memory[cache.key(r["claim"])] for r in bucket)
            encoding[dataset] = cache.metrics
        rows.extend({**r, "dataset": dataset} for r in bucket)
    if encoder:
        pairs = [p for p in find_pairs(rows, vectors, settings["threshold"]) if p["scope"] == "cross_dataset"]
    else:
        pairs = [make_pair(a, b, 1) for i, a in enumerate(rows) for b in rows[i+1:]
                 if a["dataset"] != b["dataset"] and text_key(a["claim"]) == text_key(b["claim"])]
    for pair in pairs:
        pair["judgment"] = "EXACT_SURFACE_MATCH" if text_key(pair["claim1"]) == text_key(pair["claim2"]) else "NOT_REVIEWED"
    from pipeline import write_jsonl
    filename = f"{bundle}.cross_dataset_candidates.jsonl"
    write_jsonl(output / filename, pairs)
    summary = {"policy": "report_only", "candidate_pairs": len(pairs),
        "exact_surface_pairs": sum(p["judgment"] == "EXACT_SURFACE_MATCH" for p in pairs),
        "threshold": settings["threshold"] if encoder else None,
        "embedding": encoder.metadata if encoder else None, "file": filename,
        "encoding_by_dataset": encoding,
        "note": "Candidate similarity is not a semantic equivalence decision; no cross-source deletion."}
    atomic_json(output / f"{bundle}.cross_dataset_summary.json", summary)
    return summary
