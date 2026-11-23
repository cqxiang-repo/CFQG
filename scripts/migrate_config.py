import argparse
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from cfqg.migrate import migrate_config


def main():
    p=argparse.ArgumentParser(description="Explicitly migrate config; preserve API settings and create a local-only backup")
    p.add_argument("--config",default=str(ROOT/"config.json"))
    p.add_argument("--protocol",choices=["legacy_v1","objective_v2"],required=True)
    args=p.parse_args()
    result=migrate_config(args.config,args.protocol,ROOT)
    print(f"Migrated to {result['protocol_version']}; original saved at {result['backup']}")
    return 0


if __name__=="__main__": raise SystemExit(main())
