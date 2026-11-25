"""Quota-driven construction, independent auditing, recoverable export."""
from __future__ import annotations

import contextlib
import json
import os
from collections import Counter
from pathlib import Path

from adapters import POLICIES, digest, dumps, prepare, text_key
from llm import Client, RetryableError, atomic_json

BASIS = {"shared_history", "relationship", "responsibility"}
CONSTRUCTION_PROTOCOL = "source_inspired_v1"
FIELDS = {"id", "eligible", "claimant", "verifier", "relation", "verification_basis_type",
          "verification_basis", "minimal_anchor", "claim", "evidence_quote", "reject_reason"}
NULLABLE = FIELDS - {"id", "eligible", "reject_reason"}
REJECT = {"NO_VERIFIER", "NONVIABLE_VERIFIER", "NO_VERIFIER_LINKED_BASIS", "NO_SHARED_HISTORY_BASIS",
          "ANCHOR_TOO_GENERIC", "AMBIGUOUS_PARTICIPANTS", "REQUIRES_HALLUCINATED_RELATION",
          "PUBLIC_ONLY_INFORMATION", "OTHER"}
AUDIT_REASONS = {"OK", "INVALID_VERIFIER", "NONVIABLE_VERIFIER", "NO_COMMITMENT", "ANCHOR_MISMATCH",
                 "UNSUPPORTED_FACT", "WRONG_BASIS_TYPE", "TOO_GENERIC", "OVERDETAILED", "UNNATURAL",
                 "REVERSED_FOCUS", "WRONG_LANGUAGE", "OTHER"}


def validate(records, units, stage, dataset):
    expected = {u["source_unit_id"]: u for u in units}
    ids = [r.get("id") for r in records]
    if any(not isinstance(i, str) for i in ids) or len(ids) != len(expected) or set(ids) != set(expected):
        raise ValueError("Response IDs must match the batch exactly, once each")
    for row in records:
        if stage == "auditor":
            if set(row) != {"id", "decision", "reason"} or not isinstance(row["decision"], str) or row["decision"] not in ("KEEP", "REJECT"):
                raise ValueError("Invalid audit schema/decision")
            if not isinstance(row["reason"], str) or row["reason"] not in AUDIT_REASONS:
                raise ValueError("Invalid audit reason")
            if (row["decision"] == "KEEP") != (row["reason"] == "OK"):
                raise ValueError("Audit decision/reason disagree")
            continue
        if set(row) != FIELDS or type(row["eligible"]) is not bool:
            raise ValueError("Invalid constructor schema")
        if not row["eligible"]:
            if not isinstance(row["reject_reason"], str) or row["reject_reason"] not in REJECT or any(row[x] is not None for x in NULLABLE):
                raise ValueError("Rejected constructor output must null all Claim fields")
            continue
        if any(not isinstance(row[x], str) or not row[x].strip() for x in NULLABLE):
            raise ValueError("Eligible Claim requires nonempty string fields")
        allowed = {"shared_history"} if dataset == "rocstories" else BASIS
        if row["verification_basis_type"] not in allowed or row["reject_reason"] is not None:
            raise ValueError("Invalid basis type/rejection state")
        if text_key(row["claimant"]) == text_key(row["verifier"]):
            raise ValueError("Claimant and verifier must be distinct")
        source_texts = [x["text"] for x in expected[row["id"]]["evidence"]]
        if not any(row["evidence_quote"] in text for text in source_texts):
            raise ValueError("evidence_quote is not a verbatim source span")


@contextlib.contextmanager
def exclusive_lock(directory):
    directory.mkdir(parents=True, exist_ok=True)
    handle = (directory / ".run.lock").open("a+b")
    handle.seek(0, 2)
    if handle.tell() == 0:
        handle.write(b"0")
        handle.flush()
    handle.seek(0)
    locked = False
    try:
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            locked = True
        except OSError:
            raise RuntimeError(f"Another process is using {directory}") from None
        yield
    finally:
        if locked:
            handle.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_UN)
        handle.close()


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(dumps(row) + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temp, path)


def contract(config, dataset, units, prompts):
    # Limits, quota and batch sizes may be adjusted without invalidating completed stages.
    behavior = {k: config[k] for k in ("model", "base_url", "seed", "language", "constructor_thinking",
                "auditor_thinking", "temperature", "max_tokens", "max_source_chars", "max_source_units")}
    sources = sorted({p for u in units for p in u["source_files"]})
    source_hashes = []
    import hashlib
    for name in sources:
        hasher = hashlib.sha256()
        with Path(name).open("rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                hasher.update(chunk)
        source_hashes.append([name, hasher.hexdigest()])
    code = {name: digest((Path(__file__).parent / name).read_text(encoding="utf-8"))
            for name in ("adapters.py", "pipeline.py", "llm.py", "run_claims.py")}
    return digest(dumps({"behavior": behavior, "dataset_options": config["datasets"][dataset],
        "prompts": prompts, "policy": POLICIES[dataset], "code": code,
        "units": units, "source_files": source_hashes}))


def payload(dataset, units, config, candidates=None):
    records = []
    for unit in units:
        record = {"id": unit["source_unit_id"], "source_metadata": unit["metadata"],
                  "evidence": unit["evidence"]}
        if candidates is not None:
            record["candidate"] = candidates[unit["source_unit_id"]]
        records.append(record)
    return "DATASET POLICY: " + POLICIES[dataset] + "\nCLAIM LANGUAGE: " + config["language"] + "\n" + dumps(records)


def batches(units, config, candidates=None):
    batch, size = [], 0
    for unit in units:
        extra = candidates.get(unit["source_unit_id"]) if candidates is not None else None
        cost = len(dumps(unit["evidence"])) + len(dumps(unit["metadata"])) + len(dumps(extra)) + 300
        if batch and (len(batch) >= config["batch_size"] or size + cost > config["batch_chars"]):
            yield batch
            batch, size = [], 0
        batch.append(unit)
        size += cost
    if batch:
        yield batch


def generate(client, dataset, stage, units, config, prompts):
    missing = [u for u in units if u["source_unit_id"] not in client.results[stage]]
    if not missing:
        return
    candidates = client.results["constructor"] if stage == "auditor" else None
    try:
        client.generate(stage, prompts[stage], payload(dataset, missing, config, candidates),
                        lambda records: validate(records, missing, stage, dataset))
    except RetryableError:
        # Smaller batches rescue oversized/invalid JSON without losing completed inputs.
        if len(missing) == 1:
            raise
        middle = len(missing) // 2
        generate(client, dataset, stage, missing[:middle], config, prompts)
        generate(client, dataset, stage, missing[middle:], config, prompts)


def export(directory, dataset, units, client, config, stats, status, error=None):
    accepted, rejected, seen, seen_groups = [], [], set(), set()
    reason_counts = Counter()
    all_kept = 0
    for unit in units:
        uid = unit["source_unit_id"]
        candidate = client.results["constructor"].get(uid)
        if candidate is None:
            continue
        audit = client.results["auditor"].get(uid)
        reason = None
        if not candidate["eligible"]:
            reason = "CONSTRUCTOR:" + candidate["reject_reason"]
        elif audit and audit["decision"] == "REJECT":
            reason = "AUDITOR:" + audit["reason"]
        elif audit and audit["decision"] == "KEEP":
            key = text_key(candidate["claim"])
            if key in seen or unit["source_group_id"] in seen_groups:
                reason = "DUPLICATE_CLAIM_OR_GROUP"
            else:
                seen.add(key)
                seen_groups.add(unit["source_group_id"])
                all_kept += 1
                if len(accepted) < config["target_per_dataset"]:
                    accepted.append({"claim_id": uid, "claim": candidate["claim"],
                        "source_dataset": unit["source_dataset"], "source_unit_id": uid,
                        "source_group_id": unit["source_group_id"], "source_key": unit["source_key"],
                        "source_files": unit["source_files"], "metadata": {
                            **unit["metadata"], "construction_protocol": CONSTRUCTION_PROTOCOL,
                            "source_is_verified_claim_memory": False},
                        "construction": candidate, "audit": audit})
        if reason:
            rejected.append({"source_unit_id": uid, "reason": reason})
            reason_counts[reason] += 1
    write_jsonl(directory / "claims.full.jsonl", accepted)
    # The current CFQG-repair loader accepts ONLY these two keys.
    write_jsonl(directory / "claims.jsonl", ({"claim_id": r["claim_id"], "claim": r["claim"]} for r in accepted))
    write_jsonl(directory / "rejected.jsonl", rejected)
    summary = {"dataset": dataset, "status": status, "target": config["target_per_dataset"],
        "accepted": len(accepted), "audited_unique_keep_including_reserve": all_kept,
        "model": config["model"], "language": config["language"],
        "construction_protocol": CONSTRUCTION_PROTOCOL,
        "verification_basis_counts": dict(Counter(r["construction"]["verification_basis_type"] for r in accepted)),
        "constructor_completed": len(client.results["constructor"]),
        "auditor_completed": len(client.results["auditor"]), "source_stats": stats,
        "rejection_counts": dict(reason_counts), "usage": client.usage(), "error": error}
    atomic_json(directory / "summary.json", summary)
    return summary


def run_dataset(dataset, config, config_dir, output, resume=False, dry_run=False, client_factory=Client):
    options = config["datasets"][dataset]
    path = (config_dir / options["path"]).resolve()
    print(f"[{dataset}] Reading {path}", flush=True)
    units, stats = prepare(dataset, path, options, config["seed"], config["max_source_units"], config["max_source_chars"])
    prompts = {stage: (Path(__file__).parent / "prompts" / f"{stage}.txt").read_text(encoding="utf-8")
               for stage in ("constructor", "auditor")}
    directory = output / dataset
    with exclusive_lock(directory):
        if dry_run:
            # Do not touch an existing live manifest or API output in a preflight.
            report = {"dataset": dataset, "status": "dry_run", "target": config["target_per_dataset"],
                      "source_stats": stats, "input": str(path), "sample": units[:2],
                      "note": "No API requests. Available source count does not guarantee accepted quota."}
            atomic_json(directory / "preflight.json", report)
            print(f"[{dataset}] DRY RUN: {len(units)} unique sources selected, target={config['target_per_dataset']}", flush=True)
            if len(units) < config["target_per_dataset"]:
                raise ValueError(f"{dataset}: fewer source groups than the requested Claim quota")
            return report
        signature = contract(config, dataset, units, prompts)
        manifest_path = directory / "manifest.json"
        if manifest_path.exists():
            old = json.loads(manifest_path.read_text(encoding="utf-8"))
            if not resume:
                raise ValueError(f"Existing run: {directory}. Use --resume or a new --output-dir")
            if old["signature"] != signature:
                raise ValueError("Resume contract changed (input/code/model/prompt/selection). Use a new output directory")
        else:
            if (directory / "calls").exists() and any((directory / "calls").iterdir()):
                raise ValueError("Calls exist without a manifest; use a new output directory")
            write_jsonl(directory / "sources.jsonl", units)
            atomic_json(manifest_path, {"signature": signature, "dataset": dataset, "model": config["model"],
                        "input": str(path), "seed": config["seed"], "source_stats": stats,
                        "constructor_thinking": config["constructor_thinking"],
                        "auditor_thinking": config["auditor_thinking"], "language": config["language"],
                        "construction_protocol": CONSTRUCTION_PROTOCOL})
        client = client_factory(config, directory)
        current = export(directory, dataset, units, client, config, stats, "running")
        try:
            for group in batches(units, config):
                if current["accepted"] >= config["target_per_dataset"]:
                    break
                generate(client, dataset, "constructor", group, config, prompts)
                eligible = [u for u in group if client.results["constructor"][u["source_unit_id"]]["eligible"]]
                for audit_group in batches(eligible, config, client.results["constructor"]):
                    generate(client, dataset, "auditor", audit_group, config, prompts)
                current = export(directory, dataset, units, client, config, stats, "running")
                print(f"[{dataset}] accepted={current['accepted']}/{config['target_per_dataset']} "
                      f"constructor={current['constructor_completed']} requests={client.request_count}", flush=True)
            status = "complete" if current["accepted"] >= config["target_per_dataset"] else "insufficient_sources"
            return export(directory, dataset, units, client, config, stats, status)
        except BaseException as exc:
            export(directory, dataset, units, client, config, stats, "interrupted" if isinstance(exc, KeyboardInterrupt) else "error", str(exc))
            raise
