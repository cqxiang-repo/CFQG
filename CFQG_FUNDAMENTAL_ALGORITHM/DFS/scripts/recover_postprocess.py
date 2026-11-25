"""Explicitly recover failed/partial postprocessing, preserving search."""
import argparse
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from cfqg.config import load_config
from cfqg.recover import recover_postprocess
from cfqg.utils import read_json


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",required=True,help="Failed single-claim attempt directory")
    p.add_argument("--config",default=str(ROOT/"config.json"))
    p.add_argument("--output",required=True,help="Separate new/empty recovery directory")
    p.add_argument("--mock",action="store_true")
    args=p.parse_args()
    try:
        cfg=load_config(args.config)
        original=read_json(Path(args.run)/"run_manifest.json")
        for key in ("dataset","model"): cfg[key]=original["config"][key]
        result=recover_postprocess(args.run,cfg,args.output,args.mock)
        print(f"{result['status']}: new search calls=0; new API requests={result['totals']['api_requests']}; model calls={result['totals']['calls']}")
        if result.get("error"): print(result["error"],file=sys.stderr)
        return 0 if result["status"] in {"success","no_feasible_family","no_candidate_slots","all_abstained"} else 1
    except (ValueError,OSError,KeyError) as exc:
        print(f"[ERROR] {exc}",file=sys.stderr); return 2


if __name__ == "__main__": raise SystemExit(main())
