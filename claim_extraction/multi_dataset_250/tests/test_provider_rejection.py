"""Five focused checks with at most five synthetic source items; no network."""
import io
import json
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

from adapters import prepare
from llm import (Client, FatalAPIError, ProviderContentRejected, atomic_json,
                 is_content_rejection, provider_error)
from pipeline import run_dataset
from run_claims import load_config
from test_v2 import FakeEncoder, V2Client

ROOT = Path(__file__).resolve().parents[1]
DETAIL = {"code": "data_inspection_failed", "message": "Input text data may contain inappropriate content."}


class BlockedClient(V2Client):
    blocked_stage = "constructor"
    blocked_uid = None
    fatal = False

    def request(self, stage, system, user):
        if self.fatal:
            raise FatalAPIError("HTTP 401: authentication failed")
        rows = json.loads(user) if stage == "dedup" else json.loads(user.split("\n", 2)[2])
        ids = [r["id2"] if stage == "dedup" else r["id"] for r in rows]
        if stage == self.blocked_stage and self.blocked_uid in ids:
            self.request_count += 1
            name = f"{self.request_count:07d}.json"
            atomic_json(self.calls_dir / name, {"stage": stage, "status": "http_error", "http_status": 400,
                "provider_error": DETAIL, "input_ids": ids})
            raise ProviderContentRejected(DETAIL, name)
        return super().request(stage, system, user)


class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "stories.txt"
        self.source.write_text("\n".join(f"A helped B with task {i}." for i in range(5)), encoding="utf-8")
        self.cfg = load_config(ROOT / "config.json")
        self.cfg.update(target_per_dataset=3, max_source_units=5, batch_size=5, request_attempts=1)
        self.cfg["semantic_dedup"]["enabled"] = False
        self.cfg["datasets"] = {"rocstories": {"path": str(self.source), "split": "train"}}
        self.units = prepare("rocstories", self.source, {"split": "train"}, 42, 5, 18000)[0]
        self.output = self.root / "out"
        BlockedClient.blocked_uid = self.units[2]["source_unit_id"]
        BlockedClient.blocked_stage = "constructor"
        BlockedClient.fatal = False
        self.env = patch.dict(os.environ, {"DASHSCOPE_API_KEY": "synthetic-test-key"})
        self.env.start()
        self.addCleanup(self.env.stop)

    def run_it(self, **kwargs):
        return run_dataset("rocstories", self.cfg, self.root, self.output,
                           client_factory=BlockedClient, encoder=FakeEncoder(), **kwargs)

    def test_1_exact_provider_code_and_sse_body_are_preserved(self):
        sse = 'data: ' + json.dumps({"error": DETAIL}) + '\n\n'
        self.assertTrue(is_content_rejection(provider_error(sse)))
        self.assertTrue(is_content_rejection(provider_error({"body": {"message": sse}})))
        self.assertFalse(is_content_rejection({"code": "InvalidParameter"}))
        client = Client(self.cfg, self.root / "http")
        error = urllib.error.HTTPError("https://example.invalid", 400, "Bad request", {}, io.BytesIO(sse.encode()))
        with patch("llm.urllib.request.urlopen", side_effect=error):
            with self.assertRaises(ProviderContentRejected):
                client.request("constructor", "system", "user")
        saved = json.loads((client.calls_dir / "0000001.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["provider_error"], DETAIL)

    def test_2_constructor_block_is_isolated_skipped_and_resume_does_not_retry_it(self):
        result = self.run_it()
        self.assertEqual((result["status"], result["accepted"]), ("complete", 3))
        self.assertEqual(result["provider_content_rejections"], 1)
        directory = self.output / "rocstories"
        rows = [json.loads(x) for x in (directory / "claims.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertNotIn(BlockedClient.blocked_uid, [r["claim_id"] for r in rows])
        before = len(list((directory / "calls").glob("*.json")))
        self.run_it(resume=True)
        self.assertEqual(before, len(list((directory / "calls").glob("*.json"))))

    def test_3_auditor_block_does_not_lose_other_items(self):
        BlockedClient.blocked_stage = "auditor"
        result = self.run_it()
        self.assertEqual(result["accepted"], 3)
        skipped = json.loads((self.output / "rocstories/skipped_sources.jsonl").read_text(encoding="utf-8").splitlines()[0])
        self.assertEqual(skipped["stage"], "auditor")

    def test_4_equivalence_block_is_skipped_never_treated_as_distinct(self):
        self.cfg["semantic_dedup"]["enabled"] = True
        self.cfg["target_per_dataset"] = 2
        BlockedClient.blocked_uid = self.units[1]["source_unit_id"]
        BlockedClient.blocked_stage = "dedup"
        result = self.run_it()
        self.assertEqual(result["accepted"], 2)
        self.assertEqual(result["provider_content_rejections"], 1)

    def test_5_account_failure_still_stops_without_rejecting_source_data(self):
        BlockedClient.fatal = True
        with self.assertRaises(FatalAPIError):
            self.run_it()
        self.assertFalse(list((self.output / "rocstories/source_failures").glob("*.json")))
