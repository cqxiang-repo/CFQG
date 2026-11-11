from unittest.mock import patch

from cfqg.mock import mock_response
from cfqg.parsers import ParseError
from cfqg.pipeline import run_claim
from cfqg.recover import recover_family_order
from cfqg.utils import read_json

from _support import Fixture


class RecoveryTests(Fixture):
    def test_recovery_reuses_original_search_judgments_and_raw_family(self):
        directory = self.root / "run"
        with patch("cfqg.families.parse_families", side_effect=ParseError("GROUP order must follow the earliest member in the input")):
            failed = run_claim(self.claim, self.cfg, directory, 42, mock=True)
        self.assertEqual(failed["status"], "failed")
        # Make the saved response exhibit the exact observed ordering defect,
        # while preserving the complete membership partition.
        import json
        path = next(p for p in (directory / "calls").glob("*.json") if read_json(p)["stage"] == "family")
        call = read_json(path)
        ids = [e["candidate_id"] for e in [json.loads(line) for line in (directory / "feasibility.jsonl").read_text(encoding="utf-8").splitlines()] if e["valid"]]
        raw = mock_response("family", "\n".join(f"[{cid}]" for cid in ids[1:]), "test")
        raw += "\n" + mock_response("family", f"[{ids[0]}]", "test").replace("GROUP 1", "GROUP 2")
        call["response_text"] = raw
        from cfqg.utils import write_json
        write_json(path, call)
        recovered = recover_family_order(directory, self.cfg)
        self.assertEqual(recovered["status"], "success")
        self.assertEqual(recovered["successful_challenges"], 3)
        self.assertEqual(recovered["totals"]["calls"], failed["totals"]["calls"] + 3)
        self.assertEqual(recovered["totals"]["calls_by_stage"]["expansion"], 12)
        self.assertEqual(recovered["totals"]["calls_by_stage"]["family"], 1)
        self.assertEqual(read_json(path)["response_text"], raw)
        self.assertEqual(read_json(directory / "recovery/manifest_before_family_order_fix.json")["status"], "failed")
        self.assertNotIn("error", recovered)
