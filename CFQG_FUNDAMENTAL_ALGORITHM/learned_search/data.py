"""Claim-grouped partitions and explicit filtering of unreliable outcomes."""
from collections import Counter, defaultdict
from hashlib import sha256
from random import Random

from cfqg.action_outcomes import read_jsonl
from cfqg.utils import normalize, read_json, write_json, write_jsonl

from .contracts import DATA_CONTRACTS, PREFIX_REPLAY_VERSION, PROJECTION_VERSION, SAMPLE_CONTRACT_VERSION
from .outputs import csv_rows, report

PARTITIONS = ("train", "validation", "test")


def claim_groups(entries):
    """Undirected connections from identical claim text and explicit group IDs."""
    parents = {}
    owner = {}

    def root(item):
        parents.setdefault(item, item)
        while parents[item] != item:
            parents[item] = parents[parents[item]]
            item = parents[item]
        return item

    for row in entries:
        cid = row["claim_id"]
        root(cid)
        keys = [("text", normalize(row["claim"]))]
        if row.get("group_id"):
            keys.append(("group", row["group_id"]))
        for key in keys:
            previous = owner.setdefault(key, cid)
            a, b = sorted((root(cid), root(previous)))
            parents[b] = a
    return {cid: root(cid) for cid in parents}


def split_groups(entries, fractions, seed):
    groups = claim_groups(entries)
    unique = sorted(set(groups.values()))
    Random(seed).shuffle(unique)
    if len(unique) < 3:
        raise ValueError("Train/validation/pilot holdout require at least three distinct Claim groups")
    counts = dict.fromkeys(PARTITIONS, 1)
    for _ in range(len(unique) - len(PARTITIONS)):
        part = max(PARTITIONS, key=lambda x: fractions[x] * len(unique) - counts[x])
        counts[part] += 1
    assigned, start = {}, 0
    for part in PARTITIONS:
        for group in unique[start:start + counts[part]]:
            assigned[group] = part
        start += counts[part]
    return {cid: assigned[group] for cid, group in groups.items()}


def validate_sample(row):
    if row.get("sample_contract") != SAMPLE_CONTRACT_VERSION:
        raise ValueError("Incompatible training sample contract; rebuild the outcomes")
    lineage = row.get("lineage", {})
    if lineage.get("kind") == "projected_legacy_behavior_graph":
        historical, projected = row.get("historical_step"), row.get("projected_step")
        if (lineage.get("projection_version") != PROJECTION_VERSION or
                lineage.get("prefix_replay_version") != PREFIX_REPLAY_VERSION or
                type(historical) is not int or type(projected) is not int or
                row.get("step") != historical or not 1 <= projected <= historical or
                any(p.get("edge_type") == "entity_reference" for p in row["action"]["path"])):
            raise ValueError("Incompatible historical projection or prefix replay lineage")
    elif lineage.get("kind") != "v2_on_policy":
        raise ValueError("Incompatible outcome lineage")
    before, labels = row["families_before"], row["labels"]
    ids = [f["id"] for f in before]
    if len(set(ids)) != len(ids) or len(labels["overlap"]) != len(ids):
        raise ValueError("Family IDs and overlap labels must align")
    if row["status"] != "complete" or not row.get("action_executed") or labels["valid_mask"] is not True:
        return False
    observed = row["observed_family_ids"]
    if (len(observed) != len(set(observed)) or labels["new_family"] not in (0, 1)
            or any(m not in (0, 1) for m in labels["overlap"])
            or labels["new_family"] != int(bool(set(observed) - set(ids)))
            or labels["overlap"] != [int(f in observed) for f in ids]):
        raise ValueError(f"Inconsistent supervised labels for {row['sample_id']}")
    return True


def source_hash(path):
    return sha256(path.read_bytes()).hexdigest()


def build_dataset(inputs, output, settings, mode, group_manifest=None, frozen_split=None):
    rows = [row for path in inputs for row in read_jsonl(path)]
    if not rows:
        raise ValueError("Replay inputs contain no rows")
    if len({row["sample_id"] for row in rows}) != len(rows):
        raise ValueError("Duplicate sample IDs")
    environments = {r["environment_version"] for r in rows}
    if len(environments) != 1 or environments != {settings.environment(mode == "mock")}:
        raise ValueError("Replay inputs do not match the active semantic environment")
    if {r["mode"] for r in rows} != {mode}:
        raise ValueError("Mock and real outcomes cannot mix")
    metadata = {}
    if group_manifest:
        for item in read_jsonl(group_manifest):
            cid = item["claim_id"]
            if cid in metadata:
                raise ValueError("Duplicate Claim in group manifest")
            metadata[cid] = item
    grouped_claims = {}
    accepted, rejected = [], []
    for row in rows:
        cid, text = row["claim_id"], row["claim"]
        entry = metadata.get(cid, {})
        if (entry.get("claim", text) != text or
                (cid in grouped_claims and grouped_claims[cid]["claim"] != text)):
            raise ValueError("Conflicting text for a Claim ID")
        grouped_claims[cid] = {"claim_id": cid, "claim": text, "group_id": entry.get("group_id")}
        (accepted if validate_sample(row) else rejected).append(row)
    groups = [grouped_claims[r["claim_id"]] for r in accepted]
    if frozen_split:
        frozen = read_json(frozen_split)
        if (frozen.get("data_contracts") != DATA_CONTRACTS or frozen["mode"] != mode or
                frozen["environment_version"] not in environments):
            raise ValueError("Frozen split mode or semantic environment mismatch")
        assignment = dict(frozen["claim_split"])
        if set(assignment.values()) - set(PARTITIONS) or any(g["claim_id"] not in assignment for g in groups):
            raise ValueError("Claims must be assigned in the supplied frozen split")
        if any(r["lineage"]["kind"] == "v2_on_policy" and r["behavior_policy"] == "random" and
               assignment[r["claim_id"]] != "train" for r in accepted):
            raise ValueError("New Random trajectories can only augment the frozen training group")
        splits_per_group = defaultdict(set)
        for cid, group in claim_groups(groups).items():
            splits_per_group[group].add(assignment[cid])
        if any(len(parts) > 1 for parts in splits_per_group.values()):
            raise ValueError("Frozen split leaks identical or linked Claims")
    else:
        if any(r["lineage"]["kind"] == "v2_on_policy" and r["behavior_policy"] == "random"
               for r in accepted) and mode == "real":
            raise ValueError("Real Random augmentation requires --frozen-split")
        assignment = split_groups(groups, settings.data["split"]["fractions"], settings.data["seed"])
    partitions = defaultdict(list)
    for row in accepted:
        partitions[assignment[row["claim_id"]]].append(row)
    if any(not partitions[part] for part in PARTITIONS):
        raise ValueError("Each partition needs at least one labeled action")
    for part in PARTITIONS:
        write_jsonl(output / f"{part}.jsonl", partitions[part])
    write_jsonl(output / "excluded.jsonl", rejected)
    split_rows = [{"claim_id": cid, "split": part} for cid, part in sorted(assignment.items())]
    csv_rows(output / "claim_split.csv", split_rows)
    manifest = {"mode": mode, "purpose": settings.data["split"]["purpose"],
                "seed": settings.data["seed"], "version": settings.data["dataset_version"],
                "environment_version": environments.pop(), "data_contracts": DATA_CONTRACTS.copy(),
                "code": settings.code,
                "inputs": {str(p): source_hash(p) for p in inputs}, "claim_split": assignment,
                "split_sha256": {part: source_hash(output / f"{part}.jsonl") for part in PARTITIONS},
                "excluded": len(rejected), "frozen_split": source_hash(frozen_split) if frozen_split else None,
                "claim_hashes": {cid: sha256(grouped_claims[cid]["claim"].encode()).hexdigest()
                                 for cid in assignment if cid in grouped_claims}, "counts": {
                    part: {"actions": len(partitions[part]), "claims": len({r["claim_id"] for r in partitions[part]}),
                           "novelty": dict(Counter(r["labels"]["new_family"] for r in partitions[part])),
                           "overlap": dict(Counter(m for r in partitions[part] for m in r["labels"]["overlap"]))}
                    for part in PARTITIONS}}
    write_json(output / "dataset_manifest.json", manifest)
    report(output / "dataset_report.md", "AFIT dataset", manifest["counts"])
    return manifest
