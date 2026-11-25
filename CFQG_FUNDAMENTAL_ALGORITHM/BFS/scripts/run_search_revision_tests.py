from pathlib import Path
import sys
import unittest
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
suite = unittest.defaultTestLoader.discover(str(ROOT / "revision_tests"), pattern="search_revision_checks.py")
count = suite.countTestCases()
if count > 20:
    raise SystemExit("Search revision test limit exceeded: {} > 20".format(count))
print("Search revision checks: {} (maximum 20); no real model calls.".format(count), flush=True)
result = unittest.TextTestRunner(verbosity=2).run(suite)
raise SystemExit(0 if result.wasSuccessful() else 1)
