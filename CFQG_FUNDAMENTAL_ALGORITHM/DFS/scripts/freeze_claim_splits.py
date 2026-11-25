from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cfqg.claim_splits import main
raise SystemExit(main())
