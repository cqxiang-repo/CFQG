"""Freeze first/remainder Claim manifests while source construction appends data."""
import argparse
import hashlib
from pathlib import Path

from .dataset import load_claims
from .utils import digest, read_json, write_json, write_jsonl

SOURCES = {"rocstories", "share", "msc", "teleantifraud"}


def file_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def freeze_claim_splits(source_manifest, output, first_per_source=30, total_per_source=250, resume=False):
    if (type(first_per_source) is not int or type(total_per_source) is not int
            or not 0 < first_per_source < total_per_source):
        raise ValueError("Require 0 < first_per_source < total_per_source")
    source_manifest = Path(source_manifest).resolve()
    source_spec = read_json(source_manifest)
    if set(source_spec.get("sources", {})) != SOURCES or not source_spec.get("construction_contract"):
        raise ValueError("Declare construction_contract and exactly the four named sources")
    source_paths = {name: str((source_manifest.parent / value).resolve())
                    for name, value in source_spec["sources"].items()}
    records, by_source, globally_seen = {}, {}, set()
    for name in sorted(SOURCES):
        selected = load_claims(source_paths[name])
        if len(selected) < first_per_source:
            raise ValueError("Not enough first-phase Claims in " + name)
        ids = {r["claim_id"] for r in selected}
        if globally_seen & ids:
            raise ValueError("Claim IDs overlap between sources")
        globally_seen.update(ids)
        by_source[name] = selected
        records.update({r["claim_id"]: r for r in selected})
    output = Path(output).resolve()
    if any(output == Path(value) or output.is_relative_to(Path(value)) for value in source_paths.values()):
        raise ValueError("Output must not replace a source file")
    manifest_path = output / "claims_split_manifest.json"
    if output.exists() and any(output.iterdir()) and not resume:
        raise ValueError("Existing split directory requires --resume")
    prior = read_json(manifest_path) if manifest_path.exists() else None
    settings = {"construction_contract": source_spec["construction_contract"], "source_paths": source_paths,
                "first_per_source": first_per_source, "total_per_source": total_per_source}
    if prior and prior["settings"] != settings:
        raise ValueError("Cannot change frozen split settings/construction contract")
    first_path = output / ("claims_%d.jsonl" % (4 * first_per_source))
    remaining_path = output / ("claims_%d.jsonl" % (4 * (total_per_source - first_per_source)))
    if prior:
        if file_hash(first_path) != prior["first_file_sha256"]:
            raise ValueError("Frozen first-phase file was changed")
        first = load_claims(first_path)
        actual_sources = {r["claim_id"]: name for name, values in by_source.items() for r in values}
        for record in first:
            if actual_sources.get(record["claim_id"]) != prior["claim_sources"].get(record["claim_id"]):
                raise ValueError("Frozen Claim changed data source")
            if records.get(record["claim_id"]) != record:
                raise ValueError("A frozen Claim disappeared or its text changed")
        if len(first) != 4 * first_per_source:
            raise ValueError("Wrong frozen first-phase count")
        first_by_source = {name: [r for r in first if prior["claim_sources"][r["claim_id"]] == name]
                           for name in SOURCES}
    else:
        first_by_source = {name: by_source[name][:first_per_source] for name in sorted(SOURCES)}
        first = [record for name in sorted(SOURCES) for record in first_by_source[name]]
        write_jsonl(first_path, first)
    first_ids = {r["claim_id"] for r in first}
    remaining = None
    if prior and prior.get("status") == "complete":
        if file_hash(remaining_path) != prior["remaining_file_sha256"]:
            raise ValueError("Frozen remainder file was changed")
        remaining = load_claims(remaining_path)
        if any(records.get(r["claim_id"]) != r or actual_sources.get(r["claim_id"]) != prior["claim_sources"].get(r["claim_id"]) for r in remaining):
            raise ValueError("A frozen remainder Claim disappeared or changed")
    elif all(len(values) >= total_per_source for values in by_source.values()):
        remaining = []
        for name in sorted(SOURCES):
            remaining.extend([record for record in by_source[name] if record["claim_id"] not in first_ids]
                             [:total_per_source - first_per_source])
        if remaining_path.exists():
            raise ValueError("Refusing to overwrite an unmanifested remainder file")
        write_jsonl(remaining_path, remaining)
    selected_ids = first_ids | ({r["claim_id"] for r in remaining} if remaining is not None else set())
    claim_sources = {r["claim_id"]: name for name, values in by_source.items() for r in values if r["claim_id"] in selected_ids}
    if remaining is not None:
        rest_ids = {r["claim_id"] for r in remaining}
        if len(rest_ids) != len(remaining) or first_ids & rest_ids or len(remaining) != 4 * (total_per_source - first_per_source):
            raise ValueError("Invalid overlapping/incomplete first/remainder split")
        counts = {name: sum(claim_sources[r["claim_id"]] == name for r in first + remaining) for name in SOURCES}
        if set(counts.values()) != {total_per_source}:
            raise ValueError("Combined source counts do not match the protocol")
    manifest = {"settings": settings, "construction_contract": source_spec["construction_contract"],
        "status": "complete" if remaining is not None else "awaiting_remaining_claims",
        "first_file": first_path.name, "first_file_sha256": file_hash(first_path),
        "first_claim_ids": [r["claim_id"] for r in first],
        "first_source_counts": {name: len(values) for name, values in first_by_source.items()},
        "remaining_file": remaining_path.name if remaining is not None else None,
        "remaining_file_sha256": file_hash(remaining_path) if remaining is not None else None,
        "remaining_claim_ids": [r["claim_id"] for r in remaining] if remaining is not None else [],
        "source_snapshot_sha256": {name: file_hash(path) for name, path in source_paths.items()},
        "claim_sources": claim_sources,
        "selection_rule": "Freeze first records per source once; later select ID difference in recorded source order. Frozen files are never appended or overwritten."}
    write_json(manifest_path, manifest)
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description="Freeze immutable four-source 120/880 input files; never construct Claims")
    parser.add_argument("--sources", required=True, help="JSON with construction_contract and four source paths")
    parser.add_argument("--output", required=True)
    parser.add_argument("--first-per-source", type=int, default=30)
    parser.add_argument("--total-per-source", type=int, default=250)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args(argv)
    try:
        manifest = freeze_claim_splits(args.sources, args.output, args.first_per_source, args.total_per_source, args.resume)
        print("Claim split status: " + manifest["status"])
        return 0
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print("[ERROR] " + str(exc))
        return 2
