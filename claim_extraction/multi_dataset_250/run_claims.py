"""Run from any working directory: python path/to/run_claims.py --dry-run."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from adapters import LOADERS
from llm import atomic_json
from pipeline import run_dataset, write_jsonl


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
    return config


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Construct exactly 250 audited Claims per dataset (default).")
    parser.add_argument("--config", type=Path, default=Path(__file__).with_name("config.json"))
    parser.add_argument("--datasets", nargs="+", choices=list(LOADERS), default=list(LOADERS))
    parser.add_argument("--target", type=int, help="Final accepted quota per dataset, not raw input count")
    parser.add_argument("--output-dir", type=Path, help="New output folder; never overwrites an existing run implicitly")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--dry-run", action="store_true", help="Inspect real local sources without an API key or API call")
    args = parser.parse_args(argv)
    config_path = args.config.resolve()
    config = load_config(config_path)
    if args.target is not None:
        if not 0 < args.target <= config["max_source_units"]:
            raise ValueError("--target must be positive and <= max_source_units")
        config["target_per_dataset"] = args.target
    output = args.output_dir.resolve() if args.output_dir else (config_path.parent / config["output_dir"]).resolve()
    if not args.dry_run and not os.environ.get(config["api_key_env"]):
        raise ValueError(f"Set {config['api_key_env']} before running (or use --dry-run)")
    summaries = []
    bundle = "all" if set(args.datasets) == set(LOADERS) else "_".join(dict.fromkeys(args.datasets))
    if not args.dry_run:
        atomic_json(output / f"{bundle}.summary.json", {
            "status": "running", "complete": False, "active_claims_file": None, "datasets": []})
    try:
        for dataset in dict.fromkeys(args.datasets):
            summaries.append(run_dataset(dataset, config, config_path.parent, output, args.resume, args.dry_run))
    except BaseException as exc:
        if not args.dry_run:
            atomic_json(output / f"{bundle}.summary.json", {
                "status": "interrupted" if isinstance(exc, KeyboardInterrupt) else "error", "complete": False,
                "active_claims_file": None, "datasets": summaries, "error": str(exc)})
        raise
    if args.dry_run:
        return 0
    # Bundle only the datasets explicitly selected in this invocation, after all finish.
    rows = []
    for dataset in dict.fromkeys(args.datasets):
        with (output / dataset / "claims.jsonl").open(encoding="utf-8") as handle:
            rows.extend(json.loads(line) for line in handle if line.strip())
    complete = all(s["status"] == "complete" and s["accepted"] == config["target_per_dataset"] for s in summaries)
    filename = f"{bundle}.claims.jsonl" if complete else f"{bundle}.partial.claims.jsonl"
    write_jsonl(output / filename, rows)
    atomic_json(output / f"{bundle}.summary.json", {
        "status": "complete" if complete else "incomplete", "complete": complete,
        "active_claims_file": filename, "accepted": len(rows), "datasets": summaries})
    print(f"{'COMPLETE' if complete else 'INCOMPLETE'}: {len(rows)} Claims -> {output / filename}")
    return 0 if complete else 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("Interrupted. Completed model stages are saved; rerun with --resume.", file=sys.stderr)
        raise SystemExit(130)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
