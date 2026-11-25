"""Run from any working directory: python path/to/run_claims.py --dry-run."""
from __future__ import annotations

import argparse
import contextlib
import math
import json
import os
import sys
from pathlib import Path

from adapters import AVAILABLE_DATASETS, DEFAULT_DATASETS, LOADERS
from claim_coverage import coverage_report, validate_coverage
from llm import atomic_json
from pipeline import RUN_VERSION, exclusive_lock, prepare_run, run_dataset, write_jsonl
from embedding import LocalEncoder
from llm import Client


def load_config(path):
    config = json.loads(path.read_text(encoding="utf-8-sig"))
    config["model"] = os.environ.get("CFQG_MODEL", config["model"])
    config["base_url"] = os.environ.get("DASHSCOPE_BASE_URL", config["base_url"])
    for key in ("target_per_dataset", "max_source_units", "max_source_chars", "batch_size", "batch_chars",
                "request_attempts", "max_requests_per_dataset", "max_tokens", "timeout_seconds"):
        if type(config[key]) is not int or config[key] <= 0:
            raise ValueError(f"{key} must be a positive integer")
    if config["max_source_units"] < config["target_per_dataset"]:
        raise ValueError("max_source_units must be >= target_per_dataset")
    if config["batch_chars"] < config["max_source_chars"]:
        raise ValueError("batch_chars must be >= max_source_chars")
    if config["language"] not in ("source", "English", "Simplified Chinese"):
        raise ValueError("language must be source, English or Simplified Chinese")
    for stage in ("constructor", "auditor"):
        if config[f"{stage}_thinking"] is not None and type(config[f"{stage}_thinking"]) is not bool:
            raise ValueError("thinking settings must be true, false or null (omit parameter)")
    settings = {"enabled": True, "embedding_model": "BAAI/bge-m3", "embedding_revision": None,
        "device": "cpu", "embedding_batch_size": 32, "local_files_only": False, "threshold": 0.85,
        "top_k_fallback": 0, "dedup_batch_size": 16, "dedup_thinking": False, "dedup_model": None,
        "cross_dataset_policy": "report_only", **config.get("semantic_dedup", {})}
    for key in ("enabled", "local_files_only"):
        if type(settings[key]) is not bool:
            raise ValueError(f"semantic_dedup.{key} must be boolean")
    for key in ("embedding_batch_size", "dedup_batch_size"):
        if type(settings[key]) is not int or settings[key] <= 0:
            raise ValueError(f"semantic_dedup.{key} must be positive")
    if type(settings["top_k_fallback"]) is not int or settings["top_k_fallback"] < 0:
        raise ValueError("top_k_fallback must be nonnegative")
    threshold = settings["threshold"]
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)) or not math.isfinite(threshold) or not 0 <= threshold <= 1:
        raise ValueError("semantic_dedup.threshold must be finite and within 0..1")
    if settings["dedup_thinking"] is not None and type(settings["dedup_thinking"]) is not bool:
        raise ValueError("dedup_thinking must be true, false or null")
    if settings["cross_dataset_policy"] != "report_only":
        raise ValueError("V3 supports cross_dataset_policy=report_only only")
    for key in ("embedding_model", "device"):
        if not isinstance(settings[key], str) or not settings[key].strip():
            raise ValueError(f"semantic_dedup.{key} must be a nonempty string")
    for key in ("embedding_revision", "dedup_model"):
        if settings[key] is not None and (not isinstance(settings[key], str) or not settings[key].strip()):
            raise ValueError(f"semantic_dedup.{key} must be null or a nonempty string")
    config["semantic_dedup"] = settings
    validate_coverage(config.get("coverage"), DEFAULT_DATASETS)
    config.setdefault("pilot_source_limit", None)
    return config


def bundle_name(datasets, pilot=False):
    chosen = set(datasets)
    name = "all" if chosen == set(DEFAULT_DATASETS) else "all_five" if chosen == set(AVAILABLE_DATASETS) else "_".join(datasets)
    return "pilot_" + name if pilot else name


def v3_dataset(value):
    if value == "dialfact":
        raise argparse.ArgumentTypeError("DialFact is for V2 historical analysis only; V3 uses rocstories, share, msc, teleantifraud")
    return value


def merge_outputs(output, bundle, datasets, summaries, config, error=None, cross_report=None):
    rows, full_rows = [], []
    by_dataset = {s["dataset"]: s for s in summaries}
    if len(by_dataset) != len(summaries) or set(by_dataset) - set(datasets):
        raise ValueError("Invalid bundle source summaries")
    for dataset in datasets:
        if dataset not in by_dataset:
            continue
        strict, full = ([json.loads(line) for line in (output / dataset / name).read_text(encoding="utf-8").splitlines()
                         if line.strip()] for name in ("claims.jsonl", "claims.full.jsonl"))
        if (len(strict) != by_dataset[dataset]["accepted"] or len(full) != len(strict)
                or any(set(r) != {"claim_id", "claim"} or not isinstance(r["claim_id"], str)
                       or not isinstance(r["claim"], str) or not r["claim"].strip() for r in strict)
                or any(r.get("dataset") != dataset for r in full)
                or strict != [{"claim_id": r["claim_id"], "claim": r["claim"]} for r in full]):
            raise ValueError(f"Strict/full Claim export or summary mismatch: {dataset}")
        rows.extend(strict)
        full_rows.extend(full)
    if len({r["claim_id"] for r in rows}) != len(rows):
        raise ValueError("Duplicate Claim IDs in bundle")
    pilot = bool(config.get("pilot_source_limit"))
    complete = not pilot and not error and len(summaries) == len(datasets) and all(
        s["status"] == "complete" and s["accepted"] == config["target_per_dataset"] for s in summaries)
    pilot_complete = pilot and not error and len(summaries) == len(datasets) and all(s["status"] == "pilot_complete" for s in summaries)
    filename = f"{bundle}.claims.jsonl" if complete or pilot_complete else f"{bundle}.partial.claims.jsonl"
    write_jsonl(output / filename, rows)
    missing = [d for d in datasets if d not in by_dataset]
    accepted_counts = {d: by_dataset[d]["accepted"] if d in by_dataset else None for d in datasets}
    coverage_file, coverage_error = None, None
    try:
        coverage = coverage_report(full_rows, config["coverage"], datasets=datasets)
        coverage.update(selected_datasets=datasets, missing_datasets=missing,
                        accepted_by_dataset=accepted_counts, partial=not (complete or pilot_complete),
                        target_per_dataset=None if pilot else config["target_per_dataset"])
        coverage_file = f"{bundle}.coverage.json"
        atomic_json(output / coverage_file, coverage)
    except Exception as exc:
        coverage_file = None
        coverage_error = str(exc) or type(exc).__name__
        print(f"ERROR: coverage report failed; Claims preserved: {coverage_error}", file=sys.stderr)
    cross_error = cross_report.get("error") if cross_report and cross_report.get("status") == "error" else None
    summary = {"status": "error" if error else "pilot_complete" if pilot_complete else "complete" if complete else "incomplete",
        "run_version": RUN_VERSION,
        "complete": complete, "pilot_complete": pilot_complete, "active_claims_file": filename, "accepted": len(rows),
        "datasets": summaries, "error": error, "semantic_dedup_enabled": config["semantic_dedup"]["enabled"],
        "selected_datasets": datasets, "missing_datasets": missing, "accepted_by_dataset": accepted_counts,
        "cross_dataset_policy": "report_only", "cross_dataset_report": cross_report,
        "coverage_report": coverage_file, "coverage_status": "error" if coverage_error else "complete",
        "coverage_error": coverage_error, "report_status": "error" if coverage_error or cross_error else "complete",
        "report_errors": {k: v for k, v in (("coverage", coverage_error), ("cross_dataset", cross_error)) if v}}
    atomic_json(output / f"{bundle}.summary.json", summary)
    print(f"{summary['status'].upper()}: {len(rows)} Claims -> {output / filename}")
    return 0 if (complete or pilot_complete) and not coverage_error else 2


def main(argv=None, encoder_factory=LocalEncoder, client_factory=Client):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="V3: four-source knowledge-grounded Claims with soft coverage feedback. DialFact is supported only for V2 historical analysis.")
    parser.add_argument("--config", type=Path, default=Path(__file__).with_name("config.json"))
    parser.add_argument("--datasets", nargs="+", type=v3_dataset, choices=list(DEFAULT_DATASETS), default=list(DEFAULT_DATASETS),
                        help="V3 four sources only; DialFact is for V2 historical analysis")
    parser.add_argument("--target", type=int)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--dry-run", action="store_true", help="Source read checks only: no LLM/model inference")
    parser.add_argument("--semantic-dedup", action=argparse.BooleanOptionalAction, default=None,
                        help="Enabled by default; --no-semantic-dedup is a distinct diagnostic contract")
    parser.add_argument("--pilot-source-limit", type=int, help="Attempt this many unique source groups, without an acceptance quota")
    args = parser.parse_args(argv)
    config_path = args.config.resolve()
    config = load_config(config_path)
    if args.target is not None:
        if not 0 < args.target <= config["max_source_units"]:
            raise ValueError("--target must be positive and <= max_source_units")
        config["target_per_dataset"] = args.target
    if args.semantic_dedup is not None:
        config["semantic_dedup"]["enabled"] = args.semantic_dedup
    if args.pilot_source_limit is not None:
        if args.pilot_source_limit <= 0 or args.pilot_source_limit > config["max_source_units"]:
            raise ValueError("pilot-source-limit must be positive and <= max_source_units")
        config["pilot_source_limit"] = args.pilot_source_limit
    output = args.output_dir.resolve() if args.output_dir else (config_path.parent / config["output_dir"]).resolve()
    datasets = list(dict.fromkeys(args.datasets))
    if any(dataset not in config["datasets"] for dataset in datasets):
        raise ValueError("A selected dataset is missing from config.datasets")
    if args.dry_run:
        for dataset in datasets:
            run_dataset(dataset, config, config_path.parent, output, args.resume, dry_run=True)
        return 0
    if not os.environ.get(config["api_key_env"]):
        raise ValueError(f"Set {config['api_key_env']} before running (or use --dry-run)")
    bundle = bundle_name(datasets, bool(config.get("pilot_source_limit")))
    # Locks and ALL read-only admission checks precede any formal status mutation.
    with contextlib.ExitStack() as locks:
        locks.enter_context(exclusive_lock(output / "_locks" / bundle))
        for dataset in sorted(datasets):
            locks.enter_context(exclusive_lock(output / dataset))
        encoder = encoder_factory(config["semantic_dedup"]) if config["semantic_dedup"]["enabled"] else None
        prepared = {dataset: prepare_run(dataset, config, config_path.parent, output, args.resume,
                    encoder.metadata if encoder else None) for dataset in datasets}
        summaries = []
        atomic_json(output / f"{bundle}.summary.json", {
            "status": "running", "complete": False, "active_claims_file": None, "datasets": []})
        try:
            for dataset in datasets:
                summaries.append(run_dataset(dataset, config, config_path.parent, output, args.resume,
                    client_factory=client_factory, encoder=encoder, prepared=prepared[dataset], lock_held=True))
        except BaseException as exc:
            # Only admitted, locked runs may publish their saved partial progress.
            failed_path = output / dataset / "summary.json"
            if failed_path.exists() and not any(s["dataset"] == dataset for s in summaries):
                summaries.append(json.loads(failed_path.read_text(encoding="utf-8")))
            merge_outputs(output, bundle, datasets, summaries, config, str(exc) or type(exc).__name__)
            raise
        try:
            from cross_dataset_report import report
            cross_report = report(output, bundle, datasets, encoder, config["semantic_dedup"])
        except Exception as exc:
            cross_report = {"status": "error", "error": str(exc) or type(exc).__name__, "policy": "report_only"}
            print(f"WARNING: cross-source report failed; Claims preserved: {cross_report['error']}", file=sys.stderr)
        return merge_outputs(output, bundle, datasets, summaries, config, cross_report=cross_report)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("Interrupted. Completed model stages are saved; rerun with --resume.", file=sys.stderr)
        raise SystemExit(130)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
