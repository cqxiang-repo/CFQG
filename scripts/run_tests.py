from pathlib import Path
import sys
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
suite=unittest.defaultTestLoader.discover(str(ROOT/"tests"))
count=suite.countTestCases()
if count>20:raise SystemExit("Offline test limit exceeded: {} > 20".format(count))
print("V4 offline tests: {} (maximum 20; legacy golden is an isolated single-test subprocess).".format(count),flush=True)
result=unittest.TextTestRunner(verbosity=2).run(suite)
raise SystemExit(0 if result.wasSuccessful() else 1)
