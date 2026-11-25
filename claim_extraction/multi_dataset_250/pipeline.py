"""Quota-driven construction, independent auditing, recoverable export."""
from __future__ import annotations

import contextlib
import json
import os
from collections import Counter
from pathlib import Path

from claim_coverage import (CLAIM_FORMS, KNOWLEDGE_BASES, SCENARIO_TAGS, COVERAGE_FIELDS,
                            prepare_hints, coverage_report)
from adapters import DEFAULT_DATASETS, POLICIES, digest, dumps, prepare, text_key
from llm import Client, RetryableError, ProviderContentRejected, InvalidModelResponse, atomic_json

RUN_VERSION = "claim_construction_v3"
BASIS = {"shared_history", "relationship", "responsibility", "other"}
CONSTRUCTION_PROTOCOL = "source_inspired_v2_knowledge_coverage"
FIELDS = {"id", "eligible", "claimant", "verifier", "relation", "verification_basis_type",
          "verification_basis", "minimal_anchor", "claim", "evidence_quote", "reject_reason"}
FIELDS |= COVERAGE_FIELDS
NULLABLE = FIELDS - {"id", "eligible", "reject_reason"}
REJECT = {"NO_VERIFIER", "NONVIABLE_VERIFIER", "NO_VERIFIER_LINKED_BASIS", "NO_SHARED_HISTORY_BASIS",
          "ANCHOR_TOO_GENERIC", "AMBIGUOUS_PARTICIPANTS", "REQUIRES_HALLUCINATED_RELATION",
          "PUBLIC_ONLY_INFORMATION", "OTHER", "NO_PROPOSITION", "NO_CLAIMANT_KNOWLEDGE", "NO_UNSPECIFIED_INFORMATION"}
AUDIT_REASONS = {"OK", "INVALID_VERIFIER", "NONVIABLE_VERIFIER", "NO_COMMITMENT", "ANCHOR_MISMATCH",
                 "UNSUPPORTED_FACT", "WRONG_BASIS_TYPE", "TOO_GENERIC", "OVERDETAILED", "UNNATURAL",
                 "REVERSED_FOCUS", "WRONG_LANGUAGE", "OTHER", "NO_CLAIMANT_KNOWLEDGE", "NO_UNSPECIFIED_INFORMATION", "WRONG_COVERAGE_TAG"}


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
        if row["verification_basis_type"] not in BASIS or row["reject_reason"] is not None:
            raise ValueError("Invalid basis type/rejection state")
        if row["claim_form"] not in CLAIM_FORMS:
            raise ValueError("Invalid claim_form")
        if row["knowledge_basis"] not in KNOWLEDGE_BASES:
            raise ValueError("Invalid knowledge_basis")
        if row["scenario_tag"] not in SCENARIO_TAGS:
            raise ValueError("Invalid scenario_tag")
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


def contract(config, dataset, units, prompts, stats, embedding):
    behavior = {k: config[k] for k in ("model", "base_url", "seed", "language", "constructor_thinking",
                "auditor_thinking", "temperature", "max_tokens", "max_source_chars")}
    code_files = ("adapters.py", "pipeline.py", "llm.py", "run_claims.py", "dialfact.py",
                  "embedding.py", "incremental_dedup.py", "semantic_dedup.py", "cross_dataset_report.py", "claim_coverage.py")
    code = {name: digest((Path(__file__).parent / name).read_text(encoding="utf-8")) for name in code_files}
    return digest(dumps({"version": RUN_VERSION, "behavior": behavior,
        "dataset_options": config["datasets"][dataset], "prompts": prompts, "policy": POLICIES[dataset],
        "semantic_dedup": config["semantic_dedup"], "coverage": config["coverage"], "embedding": embedding,
        "pilot_source_limit": config.get("pilot_source_limit"), "code": code,
        "source_fingerprint": stats["source_fingerprint"]}))


def payload(dataset, units, config, candidates=None, coverage_hints=None):
    records = []
    for unit in units:
        metadata = unit["metadata"]
        if dataset == "dialfact":
            metadata = {k: v for k, v in metadata.items() if k != "source_records"}
        if dataset == "msc":
            # Provenance stays in sources/full outputs; it must not compete with the response ID.
            metadata = {k: v for k, v in metadata.items() if k not in {"initial_data_id", "locations"}}
        record = {"id": unit["source_unit_id"], "source_metadata": metadata,
                  "evidence": unit["evidence"]}
        if candidates is not None:
            record["candidate"] = candidates[unit["source_unit_id"]]
        elif coverage_hints and unit["source_unit_id"] in coverage_hints:
            record["coverage_hint"] = coverage_hints[unit["source_unit_id"]]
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


def generate(client, dataset, stage, units, config, prompts, coverage_hints=None):
    missing = [u for u in units if u["source_unit_id"] not in client.results[stage]
               and u["source_unit_id"] not in client.source_failures]
    client.cache_hits[stage] += len(units) - len(missing)
    if not missing:
        return
    candidates = client.results["constructor"] if stage == "auditor" else None
    hints = coverage_hints if stage == "constructor" else None
    user = payload(dataset, missing, config, candidates, coverage_hints=hints)
    if stage == "constructor" and len(missing) > 1 and len(user) > config["batch_chars"]:
        middle = len(missing) // 2
        generate(client, dataset, stage, missing[:middle], config, prompts, coverage_hints=hints)
        generate(client, dataset, stage, missing[middle:], config, prompts, coverage_hints=hints)
        return
    try:
        client.generate(stage, prompts[stage], user,
                        lambda records: validate(records, missing, stage, dataset))
    except (RetryableError, ProviderContentRejected) as exc:
        # Smaller batches rescue oversized/invalid JSON without losing completed inputs.
        if len(missing) == 1:
            if isinstance(exc, (ProviderContentRejected, InvalidModelResponse)):
                client.skip_source(missing[0]["source_unit_id"], stage, exc)
                return
            raise
        middle = len(missing) // 2
        generate(client, dataset, stage, missing[:middle], config, prompts, coverage_hints=hints)
        generate(client, dataset, stage, missing[middle:], config, prompts, coverage_hints=hints)


def full_record(unit, candidate, audit, dataset):
    return {"claim_id": unit["source_unit_id"], "claim": candidate.get("claim"), "dataset": dataset,
        "source_dataset": unit["source_dataset"], "source_unit_id": unit["source_unit_id"],
        "source_group_id": unit["source_group_id"], "source_key": unit["source_key"], "source_files": unit["source_files"],
        "metadata": {**unit["metadata"], "construction_protocol": CONSTRUCTION_PROTOCOL,
            "source_is_verified_claim_memory": False,
            **({"construction_mode": candidate.get("construction_mode")} if dataset == "dialfact" else {})},
        "construction": candidate, "audit": audit}


def export(directory, dataset, units, client, config, stats, status, state, error=None):
    accepted = state.accepted
    state.snapshot()
    write_jsonl(directory / "claims.full.jsonl", accepted)
    write_jsonl(directory / "claims.jsonl", ({"claim_id": r["claim_id"], "claim": r["claim"]} for r in accepted))
    reasons = Counter(r["reason"] for r in state.rejected)
    rejections = [{"source_unit_id": r["source_unit_id"], "reason": r["reason"], "match": r["match"]} for r in state.rejected]
    write_jsonl(directory / "rejected.jsonl", rejections)
    write_jsonl(directory / "dedup_rejected.jsonl", [r for r in rejections if r["reason"] in
        {"DUPLICATE_CLAIM_OR_GROUP", "SEMANTIC_DUPLICATE", "EMPTY_NORMALIZED_CLAIM"}])
    write_jsonl(directory / "skipped_sources.jsonl", list(client.source_failures.values()))
    constructor = list(client.results["constructor"].values())
    auditor = list(client.results["auditor"].values())
    observed_reasons = Counter({k: v for k, v in reasons.items() if not k.startswith(("CONSTRUCTOR:", "AUDITOR:"))})
    observed_reasons.update("CONSTRUCTOR:" + r["reject_reason"] for r in constructor if not r["eligible"])
    observed_reasons.update("AUDITOR:" + r["reason"] for r in auditor if r["decision"] == "REJECT")
    audited_keep = sum(r["decision"] == "KEEP" for r in auditor)
    reserve = sum(uid not in state.processed and client.results["auditor"].get(uid, {}).get("decision") == "KEEP"
                  for uid in client.results["constructor"])
    pilot = config.get("pilot_source_limit")
    usage = client.usage()
    summary = {"dataset": dataset, "status": status, "complete": status == "complete",
        "run_version": RUN_VERSION, "run_mode": "pilot" if pilot else "formal",
        "target": None if pilot else config["target_per_dataset"], "accepted": len(accepted),
        "source_attempts": max(len(constructor), usage["stages"].get("constructor", {}).get("unique_inputs", 0)),
        "constructor_passed": sum(r["eligible"] for r in constructor),
        "constructor_completed": len(constructor), "auditor_completed": len(auditor), "auditor_passed": audited_keep,
        "audited_unique_keep_including_reserve": audited_keep, "reserve_count": reserve,
        "literal_duplicates": reasons["DUPLICATE_CLAIM_OR_GROUP"], "semantic_duplicates": reasons["SEMANTIC_DUPLICATE"],
        "empty_normalized_claims": reasons["EMPTY_NORMALIZED_CLAIM"],
        "provider_content_rejections": sum(x["reason"] == "PROVIDER_CONTENT_REJECTED" for x in client.source_failures.values()),
        "source_failure_counts": dict(Counter(x["reason"] for x in client.source_failures.values())),
        "model": config["model"], "language": config["language"], "construction_protocol": CONSTRUCTION_PROTOCOL,
        "semantic_dedup_enabled": config["semantic_dedup"]["enabled"],
        "semantic_check_scope": "retrieved same-source pairs, not a proof of universal uniqueness" if state.enabled else "not performed",
        "cross_dataset_policy": "report_only", "source_stats": stats,
        "verification_basis_counts": dict(Counter(r["construction"]["verification_basis_type"] for r in accepted)),
        "construction_mode_counts": dict(Counter(r["construction"].get("construction_mode", "not_applicable") for r in accepted)),
        "rejection_counts": dict(observed_reasons), "consumed_rejection_counts": dict(reasons),
        "usage": usage, "error": error,
        "dedup": {"completed_comparisons": len(client.results["dedup"]),
            "judgment_cache_hits_this_process": client.cache_hits["dedup"],
            "embedding": state.vectors.encoder.metadata if state.enabled else None,
            "encoding": state.vectors.metrics if state.enabled else None}}
    summary["coverage"] = coverage_report(accepted, config["coverage"], dataset=dataset)
    summary["constructor_claim_form_counts"] = dict(Counter(r["claim_form"] for r in constructor if r["eligible"]))
    if pilot:
        summary.update(pilot_source_limit=pilot, pilot_source_groups_available=stats["available_unique_units"],
            pilot_selected_sources=len(units), pilot_complete=status == "pilot_complete",
            pilot_does_not_enable_formal_dataset=True)
    atomic_json(directory / "summary.json", summary)
    if pilot:
        atomic_json(directory / "pilot_report.json", summary)
        write_jsonl(directory / "pilot_examples.jsonl", accepted[:10])
    return summary


def prepare_run(dataset, config, config_dir, output, resume=False, embedding=None):
    """Read-only admission check; caller holds locks before mutating any formal output."""
    if dataset not in DEFAULT_DATASETS:
        raise ValueError("V3 supports four sources; DialFact is for V2 historical analysis only")
    options = config["datasets"][dataset]
    path = (config_dir / options["path"]).resolve()
    print(f"[{dataset}] Reading {path}", flush=True)
    limit = min(config["max_source_units"], config.get("pilot_source_limit") or config["max_source_units"])
    units, stats = prepare(dataset, path, options, config["seed"], limit, config["max_source_chars"])
    prompts_dir = Path(__file__).parent / "prompts"
    prompts = {stage: (prompts_dir / name).read_text(encoding="utf-8") for stage, name in
               (("constructor", "constructor.txt"), ("auditor", "auditor.txt"), ("dedup", "semantic_equivalence.txt"))}
    directory = output / dataset
    signature = contract(config, dataset, units, prompts, stats, embedding)
    manifest_path = directory / "manifest.json"
    old = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else None
    if old:
        if not resume:
            raise ValueError(f"Existing run: {directory}. Use --resume or a new --output-dir")
        if old.get("version") != RUN_VERSION or old["signature"] != signature:
            raise ValueError("Resume contract changed (V3/input/code/model/embedding/prompt/coverage/selection); V2 logs cannot be reused. Use a new output directory")
        for key, value in (("target_high_water", config["target_per_dataset"]),
                           ("max_source_units", config["max_source_units"]),
                           ("max_requests_per_dataset", config["max_requests_per_dataset"]),
                           ("request_attempts", config["request_attempts"])):
            if value < old[key]:
                raise ValueError(f"Cannot decrease {key} on resume")
    elif (directory / "calls").exists() and any((directory / "calls").iterdir()):
        raise ValueError("Calls exist without a manifest; use a new output directory")
    return {"dataset": dataset, "path": path, "directory": directory, "units": units, "stats": stats,
            "prompts": prompts, "signature": signature, "embedding": embedding}


def initialize_run(prepared, config):
    directory = prepared["directory"]
    write_jsonl(directory / "sources.jsonl", prepared["units"])
    atomic_json(directory / "manifest.json", {"version": RUN_VERSION, "signature": prepared["signature"],
        "dataset": prepared["dataset"], "model": config["model"], "input": str(prepared["path"]),
        "seed": config["seed"], "source_stats": prepared["stats"], "embedding": prepared["embedding"],
        "semantic_dedup": config["semantic_dedup"], "coverage": config["coverage"], "constructor_thinking": config["constructor_thinking"],
        "auditor_thinking": config["auditor_thinking"], "language": config["language"],
        "construction_protocol": CONSTRUCTION_PROTOCOL, "target_high_water": config["target_per_dataset"],
        "max_source_units": config["max_source_units"], "max_requests_per_dataset": config["max_requests_per_dataset"],
        "request_attempts": config["request_attempts"], "pilot_source_limit": config.get("pilot_source_limit")})


def run_dataset(dataset, config, config_dir, output, resume=False, dry_run=False, client_factory=Client,
                encoder=None, prepared=None, lock_held=False):
    import contextlib
    from embedding import LocalEncoder
    from incremental_dedup import AcceptanceState
    from llm import RequestLimitError
    if dataset not in DEFAULT_DATASETS:
        raise ValueError("V3 supports four sources; DialFact is for V2 historical analysis only")
    directory = output / dataset
    with contextlib.nullcontext() if lock_held else exclusive_lock(directory):
        if dry_run:
            options = config["datasets"][dataset]
            path = (config_dir / options["path"]).resolve()
            limit = min(config["max_source_units"], config.get("pilot_source_limit") or config["max_source_units"])
            units, stats = prepare(dataset, path, options, config["seed"], limit, config["max_source_chars"])
            report = {"dataset": dataset, "status": "dry_run", "target": config["target_per_dataset"],
                "source_stats": stats, "input": str(path), "sample": units[:2],
                "semantic_dedup_enabled": config["semantic_dedup"]["enabled"], "embedding_model_loaded": False,
                "pilot_source_limit": config.get("pilot_source_limit"), "note": "Source read check only; no LLM or embedding inference."}
            atomic_json(directory / "preflight.json", report)
            print(f"[{dataset}] DRY RUN: {len(units)} source groups, target={config['target_per_dataset']}", flush=True)
            return report
        if config["semantic_dedup"]["enabled"] and encoder is None:
            encoder = LocalEncoder(config["semantic_dedup"])
        prepared = prepared or prepare_run(dataset, config, config_dir, output, resume,
                                           encoder.metadata if encoder else None)
        initialize_run(prepared, config)
        units, stats, prompts = prepared["units"], prepared["stats"], prepared["prompts"]
        cfg = {**config, "_run_signature": prepared["signature"]}
        client = client_factory(cfg, directory)
        state = AcceptanceState(directory, dataset, units, cfg, client, encoder)
        current = export(directory, dataset, units, client, cfg, stats, "running", state)
        pilot = cfg.get("pilot_source_limit")
        target = len(units) + 1 if pilot else cfg["target_per_dataset"]
        try:
            for group in batches(units, cfg):
                if len(state.accepted) >= target:
                    break
                pending = [u for u in group if u["source_unit_id"] not in state.processed]
                if not pending:
                    continue
                hints = prepare_hints(directory, pending, state.accepted, cfg, dataset, client)
                generate(client, dataset, "constructor", pending, cfg, prompts, coverage_hints=hints)
                eligible = [u for u in pending if u["source_unit_id"] not in client.source_failures
                            and client.results["constructor"][u["source_unit_id"]]["eligible"]]
                for audit_group in batches(eligible, cfg, client.results["constructor"]):
                    generate(client, dataset, "auditor", audit_group, cfg, prompts)
                rows = [full_record(u, client.results["constructor"].get(u["source_unit_id"],
                    {"id": u["source_unit_id"], "eligible": False, "claim": None, "reject_reason": None}),
                    client.results["auditor"].get(u["source_unit_id"]), dataset) for u in pending]
                state.prime([r for r in rows if r["claim_id"] not in client.source_failures
                    and r["construction"]["eligible"] and r["audit"]["decision"] == "KEEP"])
                for row in rows:
                    if len(state.accepted) >= target:
                        break
                    rejection = (client.source_failures[row["claim_id"]]["reason"] if row["claim_id"] in client.source_failures else
                                 "CONSTRUCTOR:" + row["construction"]["reject_reason"] if not row["construction"]["eligible"] else
                                 "AUDITOR:" + row["audit"]["reason"] if row["audit"]["decision"] == "REJECT" else None)
                    state.process(row, rejection)
                current = export(directory, dataset, units, client, cfg, stats, "running", state)
                print(f"[{dataset}] final_accepted={len(state.accepted)}/{target if not pilot else 'pilot'} "
                      f"attempted={current['source_attempts']} requests={client.request_count}", flush=True)
            status = "pilot_complete" if pilot else "complete" if len(state.accepted) >= target else "insufficient_sources"
            return export(directory, dataset, units, client, cfg, stats, status, state)
        except RequestLimitError as exc:
            return export(directory, dataset, units, client, cfg, stats, "budget_exhausted", state, str(exc))
        except BaseException as exc:
            export(directory, dataset, units, client, cfg, stats, "interrupted" if isinstance(exc, KeyboardInterrupt) else "error", state, str(exc))
            raise
