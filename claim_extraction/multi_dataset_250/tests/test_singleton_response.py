import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from adapters import POLICIES, digest, dumps, prepare
from incremental_dedup import validate_equivalence
from llm import Client, RetryableError, atomic_json, parse_array
from pipeline import payload, prepare_run, validate, write_jsonl
from recover_response_format import recover_dataset
from run_claims import load_config

ROOT = Path(__file__).resolve().parents[1]


class SingletonTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.config = load_config(ROOT / "config.json")
        self.config["request_attempts"] = 1
        self.client = Client(self.config, self.directory, require_key=False)
        self.uid = "source-1"
        self.units = [{"source_unit_id": self.uid}]
        self.user = 'DATASET POLICY: test\nCLAIM LANGUAGE: source\n' + dumps([{"id": self.uid}])

    def test_saved_real_auditor_response_replays_without_semantic_changes(self):
        fixture = json.loads((ROOT / "tests/fixtures/auditor_singleton_response.json").read_text(encoding="utf-8"))
        normalizations = []
        rows = parse_array(fixture["response"], expected_count=1, normalizations=normalizations)
        validate(rows, [{"source_unit_id": fixture["expected_input_ids"][0]}], "auditor", "rocstories")
        self.assertEqual(rows, [json.loads(fixture["response"])])
        self.assertEqual(hashlib.sha256(fixture["response"].encode()).hexdigest(), fixture["response_sha256"])
        self.assertEqual(normalizations[0]["type"], "singleton_object_wrapped")

    def test_object_is_only_wrapped_for_exactly_one_input(self):
        content = dumps({"id": self.uid, "decision": "KEEP", "reason": "OK"})
        self.assertEqual(len(parse_array(content, expected_count=1)), 1)
        for count in (None, 0, 2):
            with self.assertRaises(ValueError):
                parse_array(content, expected_count=count)
        for content in ('"text"', '[1]', 'null', '{"broken"'):
            with self.assertRaises(ValueError):
                parse_array(content, expected_count=1)

    def response_stub(self, raw):
        def request(stage, system, user):
            self.client.request_count += 1
            path = self.client.calls_dir / f"{self.client.request_count:07d}.json"
            event = {"stage": stage, "status": "started", "content": raw, "usage": {"total_tokens": 5}}
            atomic_json(path, event)
            return raw, path, event
        return request

    def test_live_singleton_succeeds_once_and_retains_raw_output(self):
        raw = '{"id":"source-1","decision":"KEEP","reason":"OK"}'
        with patch.object(self.client, "request", side_effect=self.response_stub(raw)) as request:
            rows = self.client.generate("auditor", "system", self.user,
                lambda records: validate(records, self.units, "auditor", "rocstories"))
        request.assert_called_once()
        event = json.loads((self.client.calls_dir / "0000001.json").read_text(encoding="utf-8"))
        self.assertEqual(event["content"], raw)
        self.assertEqual(event["status"], "success")
        self.assertEqual(event["normalizations"][0]["type"], "singleton_object_wrapped")
        self.assertEqual(rows[0]["decision"], "KEEP")

    def test_wrong_id_and_invalid_decision_are_still_rejected(self):
        for row in ({"id": "wrong", "decision": "KEEP", "reason": "OK"},
                    {"id": self.uid, "decision": "KEEP", "reason": "OTHER"}):
            with patch.object(self.client, "request", side_effect=self.response_stub(dumps(row))):
                with self.assertRaises(RetryableError):
                    self.client.generate("auditor", "system", self.user,
                        lambda records: validate(records, self.units, "auditor", "rocstories"))
        self.assertFalse(self.client.results["auditor"])

    def test_dedup_singleton_uses_pair_id_and_full_validation(self):
        row = {"pair_id": "pair-1", "decision": "DISTINCT", "reason": "different direction"}
        user = dumps([{"pair_id": "pair-1", "claim1": "I gave you a book", "claim2": "You gave me a book"}])
        with patch.object(self.client, "request", side_effect=self.response_stub(dumps(row))):
            result = self.client.generate("dedup", "system", user,
                lambda records: validate_equivalence(records, [{"pair_id": "pair-1"}]))
        self.assertEqual(result, [row])

    def saved_failure(self, row=None, request_user=None):
        row = row or {"id": self.uid, "decision": "KEEP", "reason": "OK"}
        for i in range(1, 4):
            event = {"stage": "auditor", "status": "validation_error", "error": "Response must be a JSON array of objects",
                "input_ids": [self.uid], "content": dumps(row),
                "request_sha256": digest(dumps(self.client.request_body("auditor", "system", request_user or self.user, enforce_array=False))),
                "usage": {"total_tokens": 20}}
            atomic_json(self.client.calls_dir / f"{i:07d}.json", event)
        self.client = Client(self.config, self.directory, require_key=False)

    def test_saved_failure_recovery_never_requests_or_modifies_original_calls(self):
        self.saved_failure()
        before = {p: p.read_bytes() for p in self.client.saved_files}
        with patch.object(self.client, "request", side_effect=AssertionError("No API allowed")):
            result = self.client.generate("auditor", "system", self.user,
                lambda records: validate(records, self.units, "auditor", "rocstories"))
        self.assertEqual(result[0]["id"], self.uid)
        self.assertEqual(self.client.request_count, 3)
        self.assertTrue(all(p.read_bytes() == raw for p, raw in before.items()))
        restored = Client(self.config, self.directory, require_key=False)
        self.assertEqual(restored.results["auditor"][self.uid]["decision"], "KEEP")
        self.assertEqual(restored.usage()["response_recoveries"], 1)

    def test_request_context_mismatch_cannot_reuse_a_saved_decision(self):
        self.saved_failure(request_user=self.user + " ")
        result = self.client.recover_saved_response("auditor", "system", self.user,
            lambda records: validate(records, self.units, "auditor", "rocstories"))
        self.assertIsNone(result)

    def test_original_call_tampering_invalidates_recovery(self):
        self.saved_failure()
        self.client.recover_saved_response("auditor", "system", self.user,
            lambda records: validate(records, self.units, "auditor", "rocstories"))
        path = self.client.saved_files[-1]
        path.write_text(path.read_text(encoding="utf-8") + " ", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "modified response recovery"):
            Client(self.config, self.directory, require_key=False)


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.output = self.root / "outputs"
        self.directory = self.output / "rocstories"
        self.source = self.root / "stories.txt"
        self.source.write_text("A handed B a book.", encoding="utf-8")
        self.config = load_config(ROOT / "config.json")
        self.config.update(target_per_dataset=1, max_source_units=10)
        self.config["datasets"] = {"rocstories": {"path": str(self.source), "split": "train"}}
        self.units, self.stats = prepare("rocstories", self.source, {"split": "train"}, 42, 10, 18000)
        self.prompts = {s: (ROOT / "prompts" / f).read_text(encoding="utf-8") for s, f in
            (("constructor", "constructor.txt"), ("auditor", "auditor.txt"), ("dedup", "semantic_equivalence.txt"))}
        compatibility = json.loads((ROOT / "docs/singleton_response_fix_compatibility.json").read_text(encoding="utf-8"))
        behavior = {k: self.config[k] for k in ("model", "base_url", "seed", "language", "constructor_thinking", "auditor_thinking", "temperature", "max_tokens", "max_source_chars")}
        embedding = {"model": "test-embedding", "resolved_revision": "test", "dimensions": 3}
        signature = digest(dumps({"version": "claim_construction_v2", "behavior": behavior,
            "dataset_options": self.config["datasets"]["rocstories"], "prompts": self.prompts, "policy": POLICIES["rocstories"],
            "semantic_dedup": self.config["semantic_dedup"], "embedding": embedding,
            "pilot_source_limit": None, "code": compatibility["old_code_hashes"], "source_fingerprint": self.stats["source_fingerprint"]}))
        manifest = {"version": "claim_construction_v2", "signature": signature, "embedding": embedding,
            "target_high_water": 1, "max_source_units": 10, "max_requests_per_dataset": self.config["max_requests_per_dataset"],
            "request_attempts": self.config["request_attempts"]}
        atomic_json(self.directory / "manifest.json", manifest)
        write_jsonl(self.directory / "sources.jsonl", self.units)
        write_jsonl(self.directory / "claims.jsonl", [])
        uid = self.units[0]["source_unit_id"]
        constructor = {"id": uid, "eligible": True, "claimant": "A", "verifier": "B", "relation": "shared interaction",
            "verification_basis_type": "shared_history", "verification_basis": "A gave B a book", "minimal_anchor": "A gave B a book",
            "claim": "I gave you a book.", "evidence_quote": "A handed B a book.", "reject_reason": None}
        atomic_json(self.directory / "calls/0000001.json", {"stage": "constructor", "status": "success", "records": [constructor]})
        client = Client({**self.config, "_run_signature": signature}, self.directory, require_key=False)
        user = payload("rocstories", self.units, self.config, {uid: constructor})
        atomic_json(self.directory / "calls/0000002.json", {"stage": "auditor", "status": "validation_error",
            "error": "Response must be a JSON array of objects", "input_ids": [uid],
            "content": dumps({"id": uid, "decision": "KEEP", "reason": "OK"}),
            "request_sha256": digest(dumps(client.request_body("auditor", self.prompts["auditor"], user, enforce_array=False)))})

    def test_narrow_migration_preserves_cost_logs_and_is_idempotent(self):
        before = {p: p.read_bytes() for p in (self.directory / "calls").glob("*.json")}
        with patch.object(Client, "request", side_effect=AssertionError("No API allowed")):
            result = recover_dataset("rocstories", self.config, self.root, self.output)
            repeat = recover_dataset("rocstories", self.config, self.root, self.output)
        self.assertEqual(result["paid_requests_added"], 0)
        self.assertEqual(repeat["auditor_records_recovered"], 1)
        self.assertTrue(all(p.read_bytes() == raw for p, raw in before.items()))
        prepared = prepare_run("rocstories", self.config, self.root, self.output, resume=True,
                               embedding={"model": "test-embedding", "resolved_revision": "test", "dimensions": 3})
        self.assertEqual(prepared["signature"], result["new_signature"])
        client = Client({**self.config, "_run_signature": prepared["signature"]}, self.directory, require_key=False)
        self.assertEqual(len(client.results["auditor"]), 1)

    def test_changed_task_contract_cannot_use_transport_migration(self):
        original = (self.directory / "manifest.json").read_bytes()
        self.config["language"] = "English"
        with self.assertRaisesRegex(ValueError, "exact known"):
            recover_dataset("rocstories", self.config, self.root, self.output)
        self.assertEqual(original, (self.directory / "manifest.json").read_bytes())

    def test_existing_accepted_claims_prohibit_migration(self):
        write_jsonl(self.directory / "claims.jsonl", [{"claim_id": "accepted", "claim": "We met."}])
        with self.assertRaisesRegex(ValueError, "Accepted Claims exist"):
            recover_dataset("rocstories", self.config, self.root, self.output)
