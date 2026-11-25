from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cfqg.cli import main

if __name__ == "__main__":
    # Default configuration is next to the project, even from another working directory.
    argv = sys.argv[1:]
    if "--config" not in argv and not any(x.startswith("--config=") for x in argv):
        argv = ["--config", str(ROOT / "config.json")] + argv
    raise SystemExit(main(argv))
