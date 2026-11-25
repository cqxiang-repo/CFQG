import argparse
import hashlib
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
        if saved.get("core_code_digest") != core_code_digest():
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
    batch["status"] = "running"
    write_jsonl(batch_dir / "selected_claims.jsonl", selected)
    write_json(batch_dir / "batch_manifest.json", batch)
    print(f"Output: {batch_dir}", flush=True)
    interrupted = False
    try:
        for index, record in enumerate(selected, 1):
            old = next((e for e in batch["entries"] if e["manifest"]["claim_id"] == record["claim_id"]), None)
            if old:
                status = old["manifest"]["status"]
                if status in {"success", "search_complete", "no_feasible_family", "no_candidate_slots", "all_abstained"} or not args.retry_failed:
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
            try:
                manifest = run_claim(record, cfg, attempt_dir, seed, args.mock, shared_initial=shared_states.get(record["claim_id"]))
            except KeyboardInterrupt:
                manifest = read_json(attempt_dir / "run_manifest.json")
                interrupted = True
            entry = {"attempt_path": str(attempt_dir.relative_to(batch_dir)), "manifest": manifest}
            if old:
                batch["entries"].remove(old)
                batch["history"].append(old)
            batch["entries"].append(entry)
            batch["updated_at"] = utc_now()
            write_json(batch_dir / "batch_manifest.json", batch)
            write_batch_reports(batch_dir, batch["entries"], args.mock)
            call_label = "simulated calls" if args.mock else "API calls"
            print(f"  {manifest['status']}: {manifest.get('generation_format_success', 0)} challenges; {manifest.get('totals', {}).get('calls', 0)} {call_label}", flush=True)
            if manifest.get("generation_enabled") is False:
                print("  Search-only: {} observed families; generation not run".format(manifest.get("family_count")), flush=True)
            if manifest.get("error"):
                print("  " + manifest["error"], flush=True)
            if interrupted:
                break
    finally:
        summary = write_batch_reports(batch_dir, batch["entries"], args.mock)
        all_entries = batch["history"] + batch["entries"]
        combined = {}
        for entry in all_entries:
            combined = add_totals(combined, entry["manifest"].get("totals", {}))
        summary["all_attempts_totals"] = combined
        summary["cost_note"] = "All attempts retained; simulated calls are not API requests. Missing usage/pricing is unknown."
        write_json(batch_dir / "summary.json", summary)
        has_errors = any(e["manifest"]["status"] in {"failed", "partial", "interrupted", "initialization_error", "budget_exhausted"} for e in batch["entries"])
        batch.update(status="interrupted" if interrupted else "completed_with_errors" if has_errors else "completed", finished_at=utc_now())
        write_json(batch_dir / "batch_manifest.json", batch)
    print(f"Results: {batch_dir / 'report.md'}", flush=True)
    return 130 if interrupted else 1 if has_errors else 0
