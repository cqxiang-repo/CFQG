import argparse
import hashlib
import os
import traceback
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .config import ConfigError, api_settings, config_hash, load_config, redact_config, resolve_path, validate, validate_assets
from .dataset import load_claims, sample_claims
from .schema import CONTRACT_REVISION, PROTOCOL_VERSION
from .pipeline import run_claim
from .logging import add_totals
from .prompts import PromptLibrary
from .registry import Registry
from .report import read_jsonl_if_exists, write_batch_reports
from .utils import digest, read_json, safe_slug, utc_now, write_json, write_jsonl, core_code_digest
from .shared_initial import load_shared_states
from .metrics import retryable_claim
from .analysis_compatibility import compatible_core, ANALYSIS_REVISION, compatibility_reason


def parser():
    result = argparse.ArgumentParser(description="CFQG: auto-predict objective, discover slots, generate one B-fillable English template per family")
    result.add_argument("--config", default="config.json", help="Configuration JSON (paths inside resolve relative to this file)")
    result.add_argument("--input", help="Override input claims file")
    group = result.add_mutually_exclusive_group()
    group.add_argument("--sample-size", "--sample", "-n", type=int, help="Randomly select x claims without replacement")
    group.add_argument("--all", action="store_true", help="Process all claims")
    result.add_argument("--seed", type=int, help="Override dataset sampling seed")
    result.add_argument("--model", help="Use this model ID for all six stages")
    result.add_argument("--output", help="Explicit run directory; must be new/empty unless --resume")
    result.add_argument("--mock", action="store_true", help="No network/API charges; synthetic software-test fixtures only")
    result.add_argument("--shared-init-dir", help="Read-only shared initialization directory; no independent fallback")
    result.add_argument("--check-config", action="store_true", help="Validate configuration, assets, input and credentials without API calls")
    result.add_argument("--resume", action="store_true", help="Continue the exact saved sample, preserving previous attempts")
    result.add_argument("--retry-failed", action="store_true", help="With --resume, start new attempts for failed/partial/interrupted claims")
    return result


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        return execute(args)
    except (ConfigError, ValueError, OSError, KeyError) as exc:
        # Never print raw API configuration or key values here.
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2



def _register_attempt(batch, batch_dir, attempt_dir, manifest):
    entry = {"attempt_path": str(attempt_dir.relative_to(batch_dir)), "manifest": manifest}
    old = next((e for e in batch["entries"] if e["manifest"]["claim_id"] == manifest["claim_id"]), None)
    if old:
        if old["attempt_path"] == entry["attempt_path"]:
            batch["entries"].remove(old)
        else:
            batch["entries"].remove(old)
            batch["history"].append(old)
    batch["entries"].append(entry)
    batch["updated_at"] = utc_now()
    batch.pop("active_attempt", None)


def _record_batch_failure(batch, batch_dir, exc, api):
    # stderr and a separate local directory still work when the run directory is locked.
    text = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    secret_values = [api.get("api_key"), *api.get("extra_headers", {}).values()]
    def collect(value):
        if isinstance(value, dict):
            for key, item in value.items():
                if any(token in key.lower() for token in ("key", "token", "secret", "password", "authorization")) and isinstance(item, str):
                    secret_values.append(item)
                else:
                    collect(item)
        elif isinstance(value, list):
            for item in value:
                collect(item)
    collect(api.get("extra_body", {}))
    for secret in secret_values:
        if secret:
            text = text.replace(str(secret), "[REDACTED]")
    failure = {"timestamp": utc_now(), "batch_dir": str(batch_dir),
               "active_attempt": batch.get("active_attempt") or ({"claim_id":batch["entries"][-1]["manifest"]["claim_id"], "attempt_path":batch["entries"][-1]["attempt_path"]} if batch["entries"] else None), "exception_type": type(exc).__name__,
               "errno": getattr(exc, "errno", None), "winerror": getattr(exc, "winerror", None),
               "traceback": text}
    batch.setdefault("failure_history", []).append(failure)
    batch["last_failure"] = failure
    batch["status"] = "interrupted"
    print("[BATCH INTERRUPTED] " + text, file=sys.stderr, flush=True)
    local = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".cfqg") / "CFQG" / "diagnostics"
    try:
        path = local / ("batch_failure_" + uuid.uuid4().hex + ".json")
        write_json(path, failure)
        batch["last_failure_report"] = str(path)
        print(f"Failure report: {path}", file=sys.stderr, flush=True)
    except Exception as report_error:
        print(f"[DIAGNOSTIC WRITE FAILED] {type(report_error).__name__}; traceback is printed above.", file=sys.stderr, flush=True)
    return failure


def _recover_active_attempt(batch, batch_dir):
    active = batch.get("active_attempt")
    if not active:
        return
    attempt_dir = batch_dir / active["attempt_path"]
    try:
        manifest = read_json(attempt_dir / "run_manifest.json")
    except (OSError, ValueError) as exc:
        raise ConfigError("Unregistered attempt has no readable manifest; offline recovery is required before another model request: " + str(attempt_dir)) from exc
    if manifest.get("claim_id") != active["claim_id"]:
        raise ConfigError("Pending attempt Claim ID mismatch")
    _register_attempt(batch, batch_dir, attempt_dir, manifest)
    print(f"Recovered existing attempt without model requests: {attempt_dir}", flush=True)


def execute(args):
    cfg = load_config(args.config)
    if args.retry_failed and not args.resume:
        raise ConfigError("--retry-failed requires --resume")
    if args.resume and not args.output:
        raise ConfigError("--resume requires --output pointing to the existing batch directory")
    batch_dir = Path(args.output).resolve() if args.output else None
    saved = read_json(batch_dir / "batch_manifest.json") if args.resume else None
    if saved and (saved.get("contract_revision") != CONTRACT_REVISION or saved.get("protocol_version") != PROTOCOL_VERSION):
        raise ConfigError("Resume requires matching contract_revision; use the original commit for older runs")
    if saved and bool(saved["mock"]) != args.mock:
        raise ConfigError("--mock must match the original batch")
    if args.input:
        cfg["dataset"]["input_path"] = str(Path(args.input).resolve())
    elif saved:
        cfg["dataset"]["input_path"] = saved["config"]["dataset"]["input_path"]
    if args.sample_size is not None:
        cfg["dataset"]["sample_size"] = args.sample_size
    elif saved:
        cfg["dataset"]["sample_size"] = saved["sample_size"] 
    if args.seed is not None:
        cfg["dataset"]["sampling_seed"] = args.seed
    elif saved:
        cfg["dataset"]["sampling_seed"] = saved["sampling_seed"]
    if args.model:
        cfg["model"] = dict.fromkeys(cfg["model"], args.model)
    elif saved:
        # A model override is part of the recorded experiment, so preserve it on resume.
        if cfg["model"] != saved["config"]["model"]:
            original_file_models = saved.get("config_file_models")
            if cfg["model"] == original_file_models:
                cfg["model"] = saved["config"]["model"]
    input_path = resolve_path(cfg, cfg["dataset"]["input_path"])
    records = load_claims(input_path, cfg["dataset"]["claim_field"], cfg["dataset"]["id_field"])
    if args.all:
        cfg["dataset"]["sample_size"] = len(records)
    validate(cfg)
    api = api_settings(cfg, require_key=not args.mock)
    registry = Registry(resolve_path(cfg, cfg["registry_path"]))
    prompts = PromptLibrary(resolve_path(cfg, cfg["prompts_path"]))
    validate_assets(cfg,registry,prompts)
    source_hash = hashlib.sha256(input_path.read_bytes()).hexdigest()
    selected = sample_claims(records, cfg["dataset"]["sample_size"], cfg["dataset"]["sampling_seed"])
    shared_states = {}
    shared_dir = args.shared_init_dir or (saved.get("shared_init_dir") if saved else None)
    shared_hash = None
    if shared_dir:
        shared_states, shared_hash = load_shared_states(shared_dir, selected, cfg, registry, prompts, args.mock)
    if saved:
        if saved.get("shared_manifest_hash") != shared_hash:
            raise ConfigError("Resume requires the original shared initial manifest")
        if not compatible_core(saved.get("core_code_digest")):
            raise ConfigError("Resume requires the original core source digest")
        if saved["config_hash"] != config_hash(cfg) or saved["source_file_sha256"] != source_hash:
            raise ConfigError("Resume requires the original dataset and configuration; only API key changes are allowed")
        if saved["registry_hash"] != registry.hash or saved["prompt_versions"] != prompts.versions or saved["effective_api_base_url"] != api["base_url"]:
            raise ConfigError("Resume requires the original registry, prompts, and API base URL")
        persisted = read_jsonl_if_exists(batch_dir / "selected_claims.jsonl")
        if persisted != selected:
            raise ConfigError("Saved selected_claims.jsonl does not match the original deterministic sample")
        selected = persisted
    print(f"Dataset: {len(records)} claims; selected: {len(selected)}; sampling seed: {cfg['dataset']['sampling_seed']}", flush=True)
    print("Mode: MOCK (no API requests; synthetic fixtures)" if args.mock else "Mode: REAL API", flush=True)
    if args.check_config:
        print("Configuration, prompts, registry and dataset validated. No API request was sent.", flush=True)
        return 0
    if batch_dir is None:
        stamp = datetime.now(timezone(timedelta(hours=8))).strftime("%Y%m%d_%H%M%S")
        batch_dir = resolve_path(cfg, cfg["output"]["root"]) / f"{'mock_' if args.mock else ''}run_{stamp}_{uuid.uuid4().hex[:6]}"
    if not saved and batch_dir.exists() and any(batch_dir.iterdir()):
        raise ValueError("Output directory is not empty; use a new directory or --resume")
    batch_dir.mkdir(parents=True, exist_ok=True)
    batch = saved or {"version": "4.1.0", "protocol_version":PROTOCOL_VERSION, "contract_revision":CONTRACT_REVISION, "started_at": utc_now(), "mock": args.mock, "status": "running",
                      "source_file": str(input_path), "source_file_sha256": source_hash,
                      "sample_size": len(selected), "sampling_seed": cfg["dataset"]["sampling_seed"],
                      "selected_claim_ids": [r["claim_id"] for r in selected], "config": redact_config(cfg),
                      "config_file_models": load_config(args.config)["model"], "config_hash": config_hash(cfg),
                      "registry_hash": registry.hash, "prompt_versions": prompts.versions,
                      "effective_api_base_url": api["base_url"], "entries": [], "history": [],
                      "shared_init_dir":str(Path(shared_dir).resolve()) if shared_dir else None,
                      "shared_manifest_hash":shared_hash, "core_code_digest":core_code_digest()}
    if saved and saved.get("core_code_digest") != core_code_digest():
        batch.setdefault("analysis_compatibility_history", []).append({
            "from_core":saved["core_code_digest"], "to_core":core_code_digest(),
            "analysis_revision":ANALYSIS_REVISION, "timestamp":utc_now(),
            "reason":compatibility_reason(saved["core_code_digest"])})
        batch["core_code_digest"] = core_code_digest()
    _recover_active_attempt(batch, batch_dir)
    batch["analysis_revision"] = ANALYSIS_REVISION
    batch["status"] = "running"
    write_jsonl(batch_dir / "selected_claims.jsonl", selected)
    write_json(batch_dir / "batch_manifest.json", batch)
    print(f"Output: {batch_dir}", flush=True)
    interrupted = False
    failure = None
    try:
        for index, record in enumerate(selected, 1):
            old = next((e for e in batch["entries"] if e["manifest"]["claim_id"] == record["claim_id"]), None)
            if old:
                status = old["manifest"]["status"]
                if not args.retry_failed or not retryable_claim(old["manifest"]):
                    print(f"[{index}/{len(selected)}] SKIP {record['claim_id']} ({status})", flush=True)
                    continue
            folder = batch_dir / "claims" / f"{index:03d}_{safe_slug(record['claim_id'])}_{digest(record['claim_id'])[:8]}"
            folder.mkdir(parents=True, exist_ok=True)
            attempt = 1
            while (folder / f"attempt_{attempt:03d}").exists():
                attempt += 1
            attempt_dir = folder / f"attempt_{attempt:03d}"
            seed = int(digest([cfg["random_seed"], record["claim_id"]])[:16], 16)
            print(f"[{index}/{len(selected)}] RUN {record['claim_id']} (attempt {attempt})", flush=True)
            batch["active_attempt"] = {"claim_id":record["claim_id"], "attempt_path":str(attempt_dir.relative_to(batch_dir))}
            write_json(batch_dir / "batch_manifest.json", batch)
            try:
                manifest = run_claim(record, cfg, attempt_dir, seed, args.mock, shared_initial=shared_states.get(record["claim_id"]))
            except KeyboardInterrupt:
                manifest = read_json(attempt_dir / "run_manifest.json")
                interrupted = True
            _register_attempt(batch, batch_dir, attempt_dir, manifest)
            write_json(batch_dir / "batch_manifest.json", batch)
            write_batch_reports(batch_dir, batch["entries"], args.mock, history=batch["history"])
            call_label = "simulated calls" if args.mock else "API calls"
            print(f"  {manifest['status']}: {manifest.get('generation_format_success', 0)} challenges; {manifest.get('totals', {}).get('calls', 0)} {call_label}", flush=True)
            if manifest.get("generation_enabled") is False:
                print("  Search-only: {} observed families; generation not run".format(manifest.get("family_count")), flush=True)
            if manifest.get("error"):
                print("  " + manifest["error"], flush=True)
            for detail in manifest.get("decomposition_errors", [])[:5]:
                print("  Decomposition: {} (node={}, call={})".format(detail.get("error"), detail.get("node_id"), detail.get("call_id")), flush=True)
            # A filesystem failure is a storage incident, not a model-format rejection.
            if manifest.get("error", "").startswith(("PermissionError:", "FileNotFoundError:")):
                raise OSError("Claim output could not be stored; original attempt retained: " + manifest["error"])
            if interrupted:
                break
    except Exception as exc:
        interrupted = True
        failure = exc
        _record_batch_failure(batch, batch_dir, exc, api)
        try:
            _recover_active_attempt(batch, batch_dir)
        except Exception as recovery_error:
            print(f"[ATTEMPT NOT REGISTERED] {type(recovery_error).__name__}; active_attempt path retained in batch.", file=sys.stderr, flush=True)
        raise
    finally:
        registered_ids = {e["manifest"]["claim_id"] for e in batch["entries"]}
        remaining = [r["claim_id"] for r in selected if r["claim_id"] not in registered_ids]
        has_errors = any(retryable_claim(e["manifest"]) for e in batch["entries"])
        unfinished = any(e["manifest"].get("status") == "running" for e in batch["entries"])
        batch.update(status="interrupted" if interrupted or remaining or unfinished else "completed_with_errors" if has_errors else "completed",
                     finished_at=utc_now(), unattempted_claim_ids=remaining, unattempted_claim_count=len(remaining))
        try:
            # Save the real batch status before derived reports can fail.
            write_json(batch_dir / "batch_manifest.json", batch)
            _finish_batch_reports(batch_dir, batch, args.mock)
        except Exception as report_error:
            batch["status"] = "interrupted"
            _record_batch_failure(batch, batch_dir, report_error, api)
            try:
                write_json(batch_dir / "batch_manifest.json", batch)
            except Exception:
                pass
            if failure is None:
                raise
    print(f"Results: {batch_dir / 'report.md'}", flush=True)
    return 130 if interrupted or remaining or unfinished else 1 if has_errors else 0


def _finish_batch_reports(batch_dir, batch, mock):
    summary = write_batch_reports(batch_dir, batch["entries"], mock, history=batch["history"])
    all_entries = batch["history"] + batch["entries"]
    combined = {}
    for entry in all_entries:
        combined = add_totals(combined, entry["manifest"].get("totals", {}))
    summary["all_attempts_totals"] = combined
    summary["cost_note"] = "All attempts retained; simulated calls are not API requests. Missing usage/pricing is unknown."
    write_json(batch_dir / "summary.json", summary)
