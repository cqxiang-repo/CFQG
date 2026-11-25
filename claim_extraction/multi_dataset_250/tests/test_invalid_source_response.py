"""Five focused checks, five synthetic sources, no network or model downloads."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from adapters import prepare
from llm import RetryableError
from pipeline import payload, run_dataset
from run_claims import load_config
from test_v2 import V2Client, FakeEncoder

ROOT = Path(__file__).resolve().parents[1]


class WrongIDClient(V2Client):
    stage = "constructor"
    bad_uid = None
    network_failure = False

    def request(self, stage, system, user):
        if self.network_failure:
            raise RetryableError("test network failure")
        content, path, event = super().request(stage, system, user)
        records = json.loads(content)
        if stage == self.stage:
            if stage == "dedup":
                bad_pairs = {p["pair_id"] for p in json.loads(user) if p["id2"] == self.bad_uid}
                for row in records:
                    if row["pair_id"] in bad_pairs:
                        row["pair_id"] = "wrong-pair-id"
            else:
                for row in records:
                    if row["id"] == self.bad_uid:
                        row["id"] = "train:ordered_123"
        content = json.dumps(records)
        event["content"] = content
        return content, path, event


class InvalidResponseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "stories.txt"
        self.source.write_text("\n".join(f"A helped B in situation {i}." for i in range(5)), encoding="utf-8")
        self.cfg = load_config(ROOT / "config.json")
        self.cfg.update(target_per_dataset=3, max_source_units=5, request_attempts=1, batch_size=5)
        self.cfg["semantic_dedup"]["enabled"] = False
        self.cfg["datasets"] = {"rocstories": {"path": str(self.source), "split": "train"}}
        self.units = prepare("rocstories", self.source, {"split": "train"}, 42, 5, 18000)[0]
        self.output = self.root / "out"
        WrongIDClient.bad_uid = self.units[2]["source_unit_id"]
        WrongIDClient.stage = "constructor"
        WrongIDClient.network_failure = False
        self.env = patch.dict(os.environ, {"DASHSCOPE_API_KEY": "test-key"})
        self.env.start()
        self.addCleanup(self.env.stop)

    def run_it(self, **kwargs):
        return run_dataset("rocstories", self.cfg, self.root, self.output,
                           client_factory=WrongIDClient, encoder=FakeEncoder(), **kwargs)

    def test_1_msc_provenance_id_not_sent_as_a_competing_response_id(self):
        unit = {**self.units[0], "metadata": {"initial_data_id": "train:ordered_8077", "locations": ["session_2:12"], "evidence_scope": "complete"}}
        text = payload("msc", [unit], self.cfg)
        self.assertNotIn("train:ordered_8077", text)
        self.assertIn(unit["source_unit_id"], text)
        self.assertEqual(unit["metadata"]["initial_data_id"], "train:ordered_8077")

    def test_2_constructor_wrong_id_is_skipped_with_progress_and_resume_preserved(self):
        result = self.run_it()
        self.assertEqual((result["status"], result["accepted"]), ("complete", 3))
        self.assertEqual(result["source_failure_counts"]["INVALID_MODEL_RESPONSE"], 1)
        directory = self.output / "rocstories"
        before = len(list((directory / "calls").glob("*.json")))
        self.run_it(resume=True)
        self.assertEqual(before, len(list((directory / "calls").glob("*.json"))))

    def test_3_auditor_wrong_id_does_not_drop_the_other_sources(self):
        WrongIDClient.stage = "auditor"
        result = self.run_it()
        self.assertEqual(result["accepted"], 3)
        self.assertEqual(result["source_failure_counts"]["INVALID_MODEL_RESPONSE"], 1)

    def test_4_invalid_equivalence_is_never_accepted_as_distinct(self):
        self.cfg["semantic_dedup"]["enabled"] = True
        self.cfg["target_per_dataset"] = 2
        WrongIDClient.stage = "dedup"
        WrongIDClient.bad_uid = self.units[1]["source_unit_id"]
        result = self.run_it()
        self.assertEqual(result["accepted"], 2)
        self.assertEqual(result["source_failure_counts"]["INVALID_MODEL_RESPONSE"], 1)

    def test_5_global_network_failure_is_not_misclassified_as_bad_source(self):
        WrongIDClient.network_failure = True
        with self.assertRaises(RetryableError):
            self.run_it()
        self.assertFalse(list((self.output / "rocstories/source_failures").glob("*.json")))
