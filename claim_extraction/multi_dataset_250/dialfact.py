"""Verified DialFact Personal schema, context grouping and provenance (not truth)."""
import hashlib
import json
from collections import Counter
from pathlib import Path


def load_units(path, options):
    from adapters import digest, dumps, make_unit, read_lines, text_key
    splits = options.get("splits", ["valid", "test"])
    if not splits or any(s not in ("valid", "test") for s in splits):
        raise ValueError("DialFact splits must be valid/test")
    manifest_path = path / "dataset_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    records, labels, response_labels, hashes = [], Counter(), Counter(), {}
    cid_splits, content_splits = {}, {}
    raw_count = 0
    required = {"context_id", "id", "data_type", "context", "response", "response_label", "type_label"}
    for split in splits:
        file = path / f"{split}_split.jsonl"
        hashes[file.name] = hashlib.sha256(file.read_bytes()).hexdigest()
        expected = next((x["sha256"] for x in manifest.get("files", []) if x["file"] == file.name), None)
        if expected and expected != hashes[file.name]:
            raise ValueError(f"DialFact upstream hash mismatch: {file}")
        for line, row in read_lines(file):
            raw_count += 1
            if not isinstance(row, dict) or not required <= set(row):
                raise ValueError(f"DialFact missing required fields: {file}:{line}")
            if any(not isinstance(row[k], str) or not row[k].strip() for k in required - {"context"}):
                raise ValueError(f"DialFact string field invalid: {file}:{line}")
            if not isinstance(row["context"], list) or any(not isinstance(x, str) for x in row["context"]):
                raise ValueError(f"DialFact context must be a list of strings: {file}:{line}")
            label = row["type_label"].strip().casefold()
            if label not in {"personal", "factual"}:
                raise ValueError(f"Unknown DialFact type_label {row['type_label']!r}: {file}:{line}")
            labels[f"{split}:{label}"] += 1
            response_labels[f"{split}:{row['response_label']}"] += 1
            if label != "personal":
                continue
            content = digest(dumps([text_key(t) for t in row["context"]])) if row["context"] else None
            cid_splits.setdefault(row["context_id"], set()).add(split)
            if content:
                content_splits.setdefault(content, set()).add(split)
            records.append({**row, "split": split, "file": str(file), "line": line, "context_hash": content})
    # Group repeated responses by split+context_id and repeated context content across splits.
    parents = list(range(len(records)))

    def root(i):
        while parents[i] != i:
            parents[i] = parents[parents[i]]
            i = parents[i]
        return i

    identities, contents = {}, {}
    for i, record in enumerate(records):
        key = (record["split"], record["context_id"])
        for table, identity in ((identities, key), (contents, record["context_hash"])):
            if identity is None:
                continue
            if identity in table:
                parents[root(i)] = root(table[identity])
            else:
                table[identity] = i
    groups = {}
    for i, record in enumerate(records):
        groups.setdefault(root(i), []).append(record)
    units = []
    for group in groups.values():
        evidence, seen_contexts, seen_responses = [], set(), set()
        provenance = []
        for record in group:
            cid = record["context_hash"] or f"{record['split']}:{record['context_id']}"
            if cid not in seen_contexts:
                seen_contexts.add(cid)
                for position, text in enumerate(record["context"]):
                    if text.strip():
                        evidence.append({"kind": "context_turn", "context_variant": cid,
                                         "position": position, "text": text})
            response_key = (cid, record["response"])
            if response_key not in seen_responses:
                seen_responses.add(response_key)
                evidence.append({"kind": "candidate_response", "context_variant": cid,
                                 "response_id": record["id"], "text": record["response"]})
            provenance.append({k: record[k] for k in ("split", "context_id", "id", "data_type", "type_label",
                                                       "response_label", "file", "line")})
        key = dumps(sorted({(r["split"], r["context_id"]) for r in group}))
        units.append(make_unit("dialfact", key, evidence, [r["file"] for r in group],
            source_records=provenance, upstream_revision=manifest.get("revision"),
            context_grouping="split+context_id OR normalized identical context across splits",
            response_strategy="separate_alternative_responses_not_consecutive_dialogue",
            role_mapping="ordered strings only; no personal speaker identities inferred",
            source_is_verified_claim_memory=False))
    stats = {"raw_records": raw_count, "label_counts": dict(labels), "response_label_counts": dict(response_labels),
             "personal_records": len(records), "personal_distinct_context_id_values": len(cid_splits),
             "personal_context_groups": len(units), "personal_distinct_split_context_ids": len(identities),
             "cross_split_context_id_overlap": sum(len(s) > 1 for s in cid_splits.values()),
             "cross_split_normalized_context_overlap": sum(len(s) > 1 for s in content_splits.values()),
             "context_id_overlap_note": "Raw ID collision across splits does not imply the same dialogue; grouping also checks normalized context.",
             "unknown_type_labels": [], "file_sha256": hashes, "upstream_revision": manifest.get("revision"),
             "license_file": str(path / "LICENSE.txt")}
    return units, stats


def loader(path, options):
    yield from load_units(path, options)[0]
