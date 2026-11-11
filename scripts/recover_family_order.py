import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cfqg.config import load_config
from cfqg.recover import recover_batch


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Recover legacy Family-order failures using saved groups and judgments; only generation calls are new")
    parser.add_argument("--run", required=True)
    parser.add_argument("--config", default=str(ROOT / "config.json"))
    args = parser.parse_args()
    summary = recover_batch(Path(args.run), load_config(args.config))
    print("Successful challenges:", summary["successful_challenges"])
    raise SystemExit(0 if not any(s in summary["statuses"] for s in ("failed", "partial", "interrupted")) else 1)
