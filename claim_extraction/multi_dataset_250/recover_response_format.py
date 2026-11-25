"""Zero-API recovery for the known singleton-object startup failure.

Only the explicitly recorded old/new code pair is supported. No accepted
events or semantic judgments may exist. Historical requests remain unchanged.
"""
import argparse
import hashlib
import json
from pathlib import Path

from adapters import AVAILABLE_DATASETS, digest, dumps, prepare
from llm import Client, atomic_json
from pipeline import contract, exclusive_lock, payload, validate
from run_claims import load_config


def recover_dataset(dataset, config, config_dir, output):
    directory = output / dataset
    if not (directory / "manifest.json").exists():
        return {"dataset": dataset, "status": "not_started", "paid_requests_added": 0}
    compatibility = json.loads((Path(__file__).parent / "docs/singleton_response_fix_compatibility.json").read_text(encoding="utf-8"))
    actual_code = {name: digest((Path(__file__).parent / name).read_text(encoding="utf-8"))
                   for name in compatibility["new_code_hashes"]}
    if actual_code != compatibility["new_code_hashes"]:
        raise ValueError("This recovery utility does not support the current code version")
    with exclusive_lock(directory):
        backup = directory / "response_recovery" / "singleton_format_migration"
        old_path = backup / "manifest.before.json"
        original = old_path.read_bytes() if old_path.exists() else (directory / "manifest.json").read_bytes()
        old = json.loads(original)
        current = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        if old.get("version") != "claim_construction_v2":
            raise ValueError("Only V2 startup failures are supported")
        if any((directory / "dedup_events").glob("*.json")):
            raise ValueError("Committed acceptances/rejections exist; general contract migration is prohibited")
        claims_path = directory / "claims.jsonl"
        if claims_path.exists() and claims_path.read_text(encoding="utf-8").strip():
            raise ValueError("Accepted Claims exist; use a separately reviewed migration")
        options = config["datasets"][dataset]
        source = (config_dir / options["path"]).resolve()
        limit = min(config["max_source_units"], config.get("pilot_source_limit") or config["max_source_units"])
        units, stats = prepare(dataset, source, options, config["seed"], limit, config["max_source_chars"])
        prompts_dir = Path(__file__).parent / "prompts"
        prompts = {stage: (prompts_dir / name).read_text(encoding="utf-8") for stage, name in
                   (("constructor", "constructor.txt"), ("auditor", "auditor.txt"), ("dedup", "semantic_equivalence.txt"))}
        if dataset == "dialfact":
            for stage in ("constructor", "auditor"):
                prompts[stage] += "\n" + (prompts_dir / f"dialfact_{stage}.txt").read_text(encoding="utf-8")
        behavior = {k: config[k] for k in ("model", "base_url", "seed", "language", "constructor_thinking",
                    "auditor_thinking", "temperature", "max_tokens", "max_source_chars")}
        from adapters import POLICIES
        expected_old = digest(dumps({"version": "claim_construction_v2", "behavior": behavior,
            "dataset_options": options, "prompts": prompts, "policy": POLICIES[dataset],
            "semantic_dedup": config["semantic_dedup"], "embedding": old["embedding"],
            "pilot_source_limit": config.get("pilot_source_limit"), "code": compatibility["old_code_hashes"],
            "source_fingerprint": stats["source_fingerprint"]}))
        if expected_old != old["signature"]:
            raise ValueError("Old contract does not match this exact known code/input/config/prompt baseline")
        new_signature = contract(config, dataset, units, prompts, stats, old["embedding"])
        if current["signature"] not in (old["signature"], new_signature):
            raise ValueError("Unexpected current manifest; refusing migration")
        cfg = {**config, "_run_signature": new_signature}
        client = Client(cfg, directory, require_key=False)
        if client.results["dedup"]:
            raise ValueError("Semantic judgments already exist; this narrow startup migration cannot be used")
        unit_map = {u["source_unit_id"]: u for u in units}
        constructor = client.results["constructor"]
        validate(list(constructor.values()), [unit_map[uid] for uid in constructor], "constructor", dataset)
        recoveries = []
        for uid, candidate in constructor.items():
            if not candidate["eligible"]:
                continue
            group = [unit_map[uid]]
            user = payload(dataset, group, cfg, constructor)
            recovery = client.recover_saved_response("auditor", prompts["auditor"], user,
                lambda rows: validate(rows, group, "auditor", dataset), persist=False)
            if recovery:
                recoveries.append(recovery)
        if not recoveries:
            raise ValueError("No saved singleton response passes exact request, ID and full schema checks")
        # Write backups only after every admission and replay check passed.
        backup.mkdir(parents=True, exist_ok=True)
        if not old_path.exists():
            old_path.write_bytes(original)
        state_path = directory / "dedup_state.json"
        if state_path.exists() and not (backup / "dedup_state.before.json").exists():
            (backup / "dedup_state.before.json").write_bytes(state_path.read_bytes())
        if not (backup / "call_hashes.before.json").exists():
            atomic_json(backup / "call_hashes.before.json", {
                p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in client.saved_files})
        report = {"dataset": dataset, "status": "ready_to_resume", "old_signature": old["signature"],
            "new_signature": new_signature, "constructor_records_reused": len(constructor),
            "auditor_records_recovered": sum(len(r["records"]) for r in recoveries),
            "historical_requests_preserved": client.request_count, "paid_requests_added": 0,
            "accepted_claims_added": 0, "backup": str(backup),
            "reason": "Only a one-record JSON object was wrapped in an array; semantics/IDs/fields were not rewritten."}
        migrated = {**old, "signature": new_signature,
                    "response_format_migration": {k: report[k] for k in ("old_signature", "new_signature", "reason")}}
        atomic_json(directory / "manifest.json", migrated)
        for recovery in recoveries:
            stem = Path(recovery["original_call_file"]).stem
            atomic_json(directory / "response_recovery" / ("call_" + stem + ".json"), recovery)
        if state_path.exists():
            state = json.loads(state_path.read_text(encoding="utf-8"))
            state["run_signature"] = new_signature
            atomic_json(state_path, state)
        atomic_json(backup / "report.json", report)
        hashes = json.loads((backup / "call_hashes.before.json").read_text(encoding="utf-8"))
        if any(hashlib.sha256((directory / "calls" / name).read_bytes()).hexdigest() != sha for name, sha in hashes.items()):
            raise ValueError("Historical request log changed unexpectedly")
        return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path(__file__).with_name("config.json"))
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--datasets", nargs="+", choices=list(AVAILABLE_DATASETS), default=list(AVAILABLE_DATASETS))
    args = parser.parse_args(argv)
    config_path = args.config.resolve()
    config = load_config(config_path)
    for dataset in args.datasets:
        print(dumps(recover_dataset(dataset, config, config_path.parent, args.output_dir.resolve())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
