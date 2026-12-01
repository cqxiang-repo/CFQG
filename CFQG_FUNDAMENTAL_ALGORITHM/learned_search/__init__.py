"""CFQG 2.0 learned search."""
import sys
from pathlib import Path

BASELINE = Path(__file__).resolve().parent.parent / "BFS"
sys.path.insert(0, str(BASELINE / "src"))

VERSION = "cfqg-learned-v2.0"
