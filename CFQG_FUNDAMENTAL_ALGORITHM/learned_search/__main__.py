"""Independent CFQG V2.0 stages. No stage implicitly invokes the next."""
import argparse
from hashlib import sha256
from dataclasses import replace
from pathlib import Path
import sys

from cfqg.action_outcomes import read_jsonl
from cfqg.dataset import load_claims
from cfqg.utils import digest, read_json, write_json, write_jsonl

from .analysis import analyze_runs
from .audit import archive_traces, audit_report
from .config import DEFAULT, Settings, download_assets
from .contracts import DATA_CONTRACTS
from .data import build_dataset, split_groups
from .outputs import csv_rows, report
from .projection import project_trace
from .replay import replay_batch
from .replay_progress import hide_unused_top_p_notice
from .runtime import make_decomposer, run_claim

HISTORY = DEFAULT.parents[2] / "results" / "search28_20261126" / "raw"


def args_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("audit", "replay", "build", "train", "evaluate", "run", "analyze"):
        sub = commands.add_parser(name)
        sub.add_argument("--output", required=True, type=Path)
        if name in {"audit", "replay"}:
            sub.add_argument("--raw", type=Path, default=HISTORY)
        if name in {"run", "replay", "build", "train", "evaluate"}:
            mode = sub.add_mutually_exclusive_group()
            mode.add_argument("--real", action="store_true")
            mode.add_argument("--mock", action="store_true")
        if name in {"run", "replay"}:
            sub.add_argument("--limit", type=int)
        if name == "replay":
            sub.add_argument("--trajectory", action="append")
            sub.add_argument("--max-steps", type=int)
        if name == "run":
            sub.add_argument("--claims", type=Path, required=True)
            sub.add_argument("--claim-id", action="append")
            sub.add_argument("--training-split", type=Path)
            sub.add_argument("--source-manifest", type=Path)
        if name == "build":
            sub.add_argument("--outcomes", type=Path, nargs="+", required=True)
            sub.add_argument("--group-manifest", type=Path)
            sub.add_argument("--frozen-split", type=Path)
        if name in {"train", "evaluate"}:
            sub.add_argument("--dataset", type=Path, required=True)
            sub.add_argument("--saved-pilot", action="store_true",
                             help="Use a frozen pilot dataset with its recorded environment for offline testing")
        if name == "train":
            sub.add_argument("--resume", action="store_true")
        if name == "evaluate":
            sub.add_argument("--checkpoint", type=Path, required=True)
            sub.add_argument("--split", choices=("validation", "test"), default="test")
        if name == "analyze":
            sub.add_argument("--runs", type=Path, nargs="+", required=True)
            sub.add_argument("--judgments", type=Path)
    checkpoint = commands.add_parser("check-checkpoint", help="Check a real AFIT checkpoint using local assets")
    checkpoint.add_argument("--dataset", required=True, type=Path)
    assets = commands.add_parser("download-assets")
    assets.add_argument("--asset", choices=("fst", "framenet", "encoder"), action="append", required=True)
    assets.add_argument("--confirm-download", action="store_true")
    return parser


def new_output(path, sources=(), resume=False):
    path = path.resolve()
    for source in sources:
        source = source.resolve()
        if source.is_relative_to(path) or (source.is_dir() and path.is_relative_to(source)):
            raise ValueError(f"Output and input locations must be independent: {path} and {source}")
    if resume:
        if not (path / "last.pt").is_file():
            raise ValueError("Resume requires an existing last.pt")
    else:
        path.mkdir(parents=True, exist_ok=False)
    return path


def select(items, ids, get_id, limit):
    if ids:
        requested = set(ids)
        items = [i for i in items if get_id(i) in requested]
        if {get_id(i) for i in items} != requested:
            raise ValueError(f"Requested IDs unavailable: {sorted(requested - {get_id(i) for i in items})}")
    if limit is not None:
        if limit <= 0:
            raise ValueError("Limit must be positive")
        items = items[:limit]
    if not items:
        raise ValueError("No matching entries")
    return items


def collect_output_rows(run_dir, record, manifest, mock):
    return [
        {"sample_id": f"{manifest['search_policy']}:{record['claim_id']}:{manifest['started_at']}:{row['step']}",
         "trajectory_id": run_dir.name, "claim_id": record["claim_id"], "claim": record["claim"],
         "source_dataset": record.get("source_dataset", "unknown"),
         "behavior_policy": manifest["search_policy"], "step": row["step"],
         "mode": "mock" if mock else "real", "dataset_version": manifest["dataset_version"],
         "environment_version": manifest["learned"]["environment_version"],
         "sample_contract": manifest["learned"]["data_contracts"]["training_sample"],
         "lineage": {"kind": "v2_on_policy", "seed": manifest["seed"],
                     "run": str(run_dir), "registry_hash": manifest["registry_hash"]},
         **{k: row.get(k) for k in ("action", "families_before", "status", "labels",
                                    "action_executed", "observed_family_ids")}}
        for row in read_jsonl(run_dir / "steps.jsonl") if row["action_executed"]
    ]


def run_batch(args, settings, mock):
    claims = select(load_claims(args.claims), args.claim_id, lambda c: c["claim_id"], args.limit)
    if args.source_manifest:
        items = read_jsonl(args.source_manifest)
        sources = {r["claim_id"]: r["source_dataset"] for r in items}
        if len(items) != len(sources) or any(c["claim_id"] not in sources for c in claims):
            raise ValueError("Source manifest must cover the selected Claims with unique IDs")
        for claim in claims:
            claim["source_dataset"] = sources[claim["claim_id"]]
    elif mock:
        for claim in claims:
            claim["source_dataset"] = "synthetic"
    if len({c["claim_id"] for c in claims}) != len(claims):
        raise ValueError("Duplicate Claim ID")
    policy = settings.data["search"]["policy"]
    if not mock and args.limit is None and not args.claim_id and not args.training_split:
        raise ValueError("Select the intended real pilot Claims with --limit, --claim-id or --training-split")
    if not mock and policy == "random":
        if not args.training_split:
            raise ValueError("Real Random collection requires a frozen training split manifest")
        split = read_json(args.training_split)
        if (split.get("data_contracts") != DATA_CONTRACTS or split.get("mode") != "real" or
                split.get("environment_version") != settings.environment(False)):
            raise ValueError("Random collection requires a real split from the same semantic environment")
        if any(split["claim_split"].get(c["claim_id"]) != "train" or
               split["claim_hashes"].get(c["claim_id"]) != sha256(c["claim"].encode()).hexdigest()
               for c in claims):
            raise ValueError("Random collection must contain only training Claim IDs")
    output = new_output(args.output, [args.claims])
    decomposer = make_decomposer(settings, mock)
    scorer = None
    if policy == "afit":
        from .train import make_scorer
        scorer = make_scorer(settings, mock)
    manifests, outcomes = [], []
    for record in claims:
        rid = "claim_" + digest([record["claim_id"], record["claim"]])[:16]
        run_dir = output / rid
        run_dir.mkdir()
        manifest = run_claim(record, run_dir, settings, decomposer, scorer, mock, confirmed=args.real)
        manifests.append({"claim_id": record["claim_id"], "directory": rid,
                          "status": manifest["status"], "error": manifest["error"],
                          "search_status": manifest["search_status"],
                          "search_stop_reason": manifest["search_stop_reason"],
                          "generation_status": manifest["generation_status"],
                          "generation_error": manifest["generation_error"],
                          "family_shortfall": manifest["family_shortfall"],
                          "generation_abstentions": manifest["generation_abstention_count"],
                          "generation_failures": manifest["generation_failure_count"],
                          "expansions": manifest["expansion_attempts"],
                          "families": manifest["family_count"], "challenges": manifest["challenge_count"]})
        outcomes.extend(collect_output_rows(run_dir, record, manifest, mock))
        write_jsonl(output / "action_family_outcomes.jsonl", outcomes)
        write_json(output / "batch.json", {"learned": settings.manifest(mock), "entries": manifests})
    csv_rows(output / "batch.csv", manifests)
    report(output / "batch.md", "Online CFQG pilot", {"mode": "mock" if mock else "real", "runs": manifests})
    return int(any(m["status"] != "complete" for m in manifests))


def execute(args):
    settings = Settings(args.config)
    command = args.command
    if command == "download-assets":
        download_assets(settings, args.asset, args.confirm_download)
        return 0
    if command == "check-checkpoint":
        from .afit import make_encoder
        from .train import restore_dataset_model
        checkpoint = settings.resolve(settings.data["assets"]["checkpoint"])
        _, control, _ = restore_dataset_model(checkpoint, settings, make_encoder(settings, False),
                                              False, args.dataset)
        print(f"[AFIT] checkpoint 已通过当前真实语义环境、E5 和数据集校验：{checkpoint}\n"
              f"语义指纹：{control['environment_version']}", flush=True)
        return 0
    mock = not getattr(args, "real", False)
    if command in {"run", "replay"} and not mock:
        settings.guard_real(args.real)
    if command == "replay" and not (args.trajectory or args.limit):
        raise ValueError("Select historical trajectories explicitly using --trajectory or --limit")
    if command in {"audit", "replay"}:
        output = new_output(args.output, [args.raw])
        if command == "replay":
            print(f"[Replay] {'Mock' if mock else '真实'}模式，正在读取归档并核验历史动作。输出：{output}", flush=True)
        traces = list(archive_traces(args.raw, settings.registry))
        if command == "audit":
            audit_report(traces, output, settings.registry, settings.data["search"])
            audit = read_json(output / "trace_audit.json")
            kept = {r["trajectory_id"] for r in audit["trajectories"] if r.get("projected_actions")}
            entries = [{"claim_id": t.manifest["claim_id"], "claim": t.manifest["original_claim"]}
                       for t in traces if t.id in kept]
            if len({e["claim_id"] for e in entries}) >= 3:
                write_json(output / "pilot_claim_split.json", {
                    "purpose": "pilot_development", "seed": settings.data["seed"],
                    "claim_split": split_groups(entries, settings.data["split"]["fractions"], settings.data["seed"])})
            return 0
        selected = select([t for t in traces if t.initial and t.steps],
                          args.trajectory, lambda t: t.id, args.limit)
        if args.max_steps is not None:
            if args.max_steps < 1:
                raise ValueError("Replay max steps must be positive")
            selected = [replace(t, steps=t.steps[:args.max_steps]) for t in selected]
        projected = [(t, project_trace(t, settings.registry, settings.data["search"])) for t in selected]
        empty = [t.id for t, projection in projected if not projection.steps]
        if empty:
            raise ValueError(f"No potential actions in the selected projected prefixes: {empty}")
        print(f"[Replay] {len(projected)} 条轨迹通过投影，共 {sum(len(p.steps) for _, p in projected)} 个可尝试动作。"
              f"正在准备{'合成分析器' if mock else '本地 FST 和 FrameNet'}。", flush=True)
        with hide_unused_top_p_notice():
            result = replay_batch(projected, output, settings, make_decomposer(settings, mock),
                                  mock, confirmed=args.real, show_progress=True)
        return 130 if result["status"] == "interrupted" else int(result["status"] != "complete")
    if command == "run":
        return run_batch(args, settings, mock)
    if command == "build":
        if not (args.mock or args.real):
            raise ValueError("Specify --mock or --real to build the intended dataset")
        output = new_output(args.output, args.outcomes)
        build_dataset(args.outcomes, output, settings, "mock" if mock else "real",
                      args.group_manifest, args.frozen_split)
        return 0
    if command in {"train", "evaluate"}:
        if not (args.mock or args.real):
            raise ValueError("Specify --mock or --real to select the intended data and encoder")
        from .train import evaluate_model, training_loop
        output = new_output(args.output, [args.dataset], getattr(args, "resume", False))
        if command == "train":
            training_loop(settings, args.dataset, output, mock, args.resume, saved_pilot=args.saved_pilot)
        else:
            evaluate_model(settings, args.dataset, args.checkpoint, args.split, output, mock,
                           saved_pilot=args.saved_pilot)
        return 0
    output = new_output(args.output, args.runs)
    analyze_runs(args.runs, output, args.judgments)
    return 0


def main():
    try:
        return execute(args_parser().parse_args())
    except KeyboardInterrupt:
        print("Interrupted. Inspect the existing output directory before starting a new attempt.", file=sys.stderr)
        return 130
    except (ValueError, OSError, KeyError, TypeError, RuntimeError, ImportError) as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
