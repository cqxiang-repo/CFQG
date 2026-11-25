import argparse
from pathlib import Path
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cfqg.config import load_config
from cfqg.replay import replay_prefix
from cfqg.utils import read_json, write_json


def main():
    parser = argparse.ArgumentParser(description="Reconstruct actual search prefixes; optionally run fresh postprocessing")
    parser.add_argument("--run", required=True, help="A single claim attempt directory or an entire batch directory")
    parser.add_argument("--config", default=str(ROOT / "config.json"))
    parser.add_argument("--steps", nargs="+", type=int, default=[3, 6, 9, 12])
    parser.add_argument("--output", help="New/empty output directory")
    parser.add_argument("--postprocess", action="store_true", help="Fresh feasibility/family/generation; charges API calls unless --mock")
    parser.add_argument("--mock", action="store_true")
    args = parser.parse_args()
    try:
        cfg = load_config(args.config)
        source = Path(args.run).resolve()
        if (source / "batch_manifest.json").exists():
            batch = read_json(source / "batch_manifest.json")
            runs = [source / e["attempt_path"] for e in batch["entries"]]
            # Preserve saved sampling/CLI overrides for exact comparison without changing the local key.
            for key in ("dataset", "model"):
                cfg[key] = batch["config"][key]
        else:
            runs = [source]
            source_manifest = read_json(source / "run_manifest.json")
            for key in ("dataset", "model"):
                cfg[key] = source_manifest["config"][key]
        output = Path(args.output).resolve() if args.output else source / ("prefix_replay_" + uuid.uuid4().hex[:8])
        if output.exists() and any(output.iterdir()):
            raise ValueError("Replay output must be new or empty")
        results = []
        for index, run in enumerate(runs, 1):
            for step in args.steps:
                try:
                    result = replay_prefix(run, step, cfg, output / f"claim_{index:03d}" / f"step_{step:02d}", args.postprocess, args.mock)
                except (ValueError, OSError, KeyError) as exc:
                    result = {"step": step, "status": "unavailable_or_failed", "error": str(exc)}
                results.append({"source_run": str(run), **result})
                print(f"Claim {index}, step {step}: {result['status']}", flush=True)
        write_json(output / "replay_summary.json", results)
        print(f"Output: {output}")
        return 1 if any(r["status"] in {"failed", "partial", "unavailable_or_failed"} for r in results) else 0
    except (ValueError, OSError, KeyError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
