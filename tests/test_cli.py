import contextlib
import io
from unittest.mock import patch

from cfqg.cli import main
from cfqg.config import ConfigError, validate
from cfqg.dataset import load_claims, sample_claims
from cfqg.mock import mock_response
from cfqg.utils import read_json, write_json

from _support import Fixture, ROOT


class CliTests(Fixture):
    def save_cfg(self):
        self.cfg["registry_path"] = str(ROOT / "config/atomic_registry_legacy_v1.json")
        self.cfg["prompts_path"] = str(ROOT / "prompts/legacy_v1")
        self.cfg["dataset"]["input_path"] = str(ROOT / "rocstories_silver_v2.jsonl")
        path = self.root / "config.json"
        write_json(path, {k: v for k, v in self.cfg.items() if not k.startswith("_")})
        return path

    def call_cli(self, *args):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return main(list(args))

    def test_sampling_reproducible_and_no_replacement(self):
        records = load_claims(ROOT / "rocstories_silver_v2.jsonl")
        self.assertEqual(len(records), 48)
        sample = sample_claims(records, 7, 42)
        self.assertEqual(sample, sample_claims(records, 7, 42))
        self.assertEqual(len({r["claim_id"] for r in sample}), 7)
        with self.assertRaises(ValueError):
            sample_claims(records, 49, 42)

    def test_resume_keeps_saved_sample_and_does_not_repeat_success(self):
        cfg_path = self.save_cfg()
        args = ("--config", str(cfg_path), "--mock", "--output", str(self.root / "batch"))
        self.assertEqual(self.call_cli(*args, "--sample-size", "1"), 0)
        first = read_json(self.root / "batch/batch_manifest.json")
        self.assertEqual(self.call_cli(*args, "--resume"), 0)
        second = read_json(self.root / "batch/batch_manifest.json")
        self.assertEqual(first["selected_claim_ids"], second["selected_claim_ids"])
        self.assertEqual(first["entries"], second["entries"])
        self.assertEqual(second["history"], [])

    def test_retry_failed_preserves_attempt_and_counts_all_costs(self):
        cfg_path = self.save_cfg()
        args = ("--config", str(cfg_path), "--mock", "--output", str(self.root / "batch"))
        def stub(stage, user, cid):
            return "invalid" if stage == "generation" else mock_response(stage, user, cid)
        with patch("cfqg.mock.mock_response", side_effect=stub):
            self.assertEqual(self.call_cli(*args, "--sample-size", "1"), 1)
        self.assertEqual(self.call_cli(*args, "--resume", "--retry-failed"), 0)
        batch = read_json(self.root / "batch/batch_manifest.json")
        self.assertEqual(len(batch["history"]), 1)
        self.assertEqual(batch["history"][0]["manifest"]["status"], "failed")
        self.assertEqual(batch["entries"][0]["manifest"]["status"], "success")
        self.assertIn("attempt_002", batch["entries"][0]["attempt_path"])
        summary = read_json(self.root / "batch/summary.json")
        self.assertGreater(summary["all_attempts_totals"]["calls"], summary["latest_attempt_totals"]["calls"])

    def test_config_rejects_silent_algorithm_changes(self):
        self.cfg["search"]["online_feasibility"] = True
        with self.assertRaises(ConfigError):
            validate(self.cfg)

    def test_check_config_makes_no_network_calls_or_output_run(self):
        cfg_path = self.save_cfg()
        with patch("cfqg.llm_client.LLMClient.call", side_effect=AssertionError("No API call expected")):
            self.assertEqual(self.call_cli("--config", str(cfg_path), "--mock", "--check-config", "--output", str(self.root / "never_created")), 0)
        self.assertFalse((self.root / "never_created").exists())
