import argparse
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from cfqg.migrate import create_v3_config


def main():
    parser=argparse.ArgumentParser(description="Create separate V3 configuration, preserving the original file")
    parser.add_argument("--source",default=str(ROOT/"config.json"))
    parser.add_argument("--output",default=str(ROOT/"config.v3.local.json"))
    args=parser.parse_args();result=create_v3_config(args.source,args.output,ROOT)
    print("Created "+result["output"]+"; original configuration preserved.")
    return 0


if __name__=="__main__":raise SystemExit(main())
