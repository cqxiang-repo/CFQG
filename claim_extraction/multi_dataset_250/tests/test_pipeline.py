from __future__ import annotations

import copy
import io
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from adapters import msc, prepare, share, teleantifraud
from llm import Client, FatalAPIError, RequestLimitError, RetryableError, atomic_json, stream_response
from pipeline import export, run_dataset, validate
from run_claims import load_config, main

ROOT = Path(__file__).resolve().parents[1]


def candidate(unit, claim=None):
    return {"id": unit["source_unit_id"], "eligible": True, "claimant": "A", "verifier": "B",
        "relation": "direct interaction", "verification_basis_type": "shared_history",
        "verification_basis": "B gave A a book", "minimal_anchor": "B gave A a book",
        "claim": claim or "You gave me a book.", "evidence_quote": unit["evidence"][0]["text"],
        "claim_form": "event", "knowledge_basis": "direct_participation", "scenario_tag": "personal_assistance", "reject_reason": None}


class FakeClient(Client):
    interrupt = False

    def request(self, stage, system, user):
        self.request_count += 1
        path = self.calls_dir / f"{self.request_count:07d}.json"
        event = {"stage": stage, "status": "started"}
        atomic_json(path, event)
        if stage == "auditor" and self.interrupt:
            raise KeyboardInterrupt()
        rows = json.loads(user.split("\n", 2)[2])
        result = []
        for row in rows:
            line = row["source_metadata"]["line"]
            if stage == "constructor":
                unit = {"source_unit_id": row["id"], "evidence": row["evidence"]}
                record = candidate(unit, "You gave me a book." if line in (2, 3) else f"You gave me book {line}.")
                if line == 1:
                    record = {key: None for key in record}
                    record.update(id=row["id"], eligible=False, reject_reason="NO_VERIFIER")
            else:
                record = {"id": row["id"], "decision": "REJECT" if line == 4 else "KEEP",
                          "reason": "UNSUPPORTED_FACT" if line == 4 else "OK"}
            result.append(record)
        event.update(content=json.dumps(result), usage={"total_tokens": 100})
        return json.dumps(result), path, event


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.input = self.root / "stories.txt"
        self.input.write_text("\n".join(f"A gave B book {i}." for i in range(1, 15)), encoding="utf-8")
        self.config = load_config(ROOT / "config.json")
        self.config.update(target_per_dataset=3, seed=42, max_source_units=50, batch_size=5,
                           request_attempts=1, output_dir=str(self.root / "outputs"))
        self.config["semantic_dedup"]["enabled"] = False
        self.config["datasets"] = {"rocstories": {"path": str(self.input), "split": "train"}}
        self.output = self.root / "outputs"
        self.env = patch.dict(os.environ, {"DASHSCOPE_API_KEY": "local-test-key"})
        self.env.start()
        self.addCleanup(self.env.stop)
        FakeClient.interrupt = False

    def run_it(self, **kwargs):
        return run_dataset("rocstories", self.config, self.root, self.output, client_factory=FakeClient, **kwargs)

    def test_exact_quota_and_strict_two_field_export(self):
        result = self.run_it()
        self.assertEqual((result["status"], result["accepted"]), ("complete", 3))
        rows = [json.loads(x) for x in (self.output / "rocstories/claims.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(set(x) == {"claim_id", "claim"} for x in rows))
        self.assertEqual(len({x["claim"] for x in rows}), 3)
        self.assertGreaterEqual(result["audited_unique_keep_including_reserve"], 3)

    def test_completed_resume_makes_no_calls(self):
        first = self.run_it()
        second = self.run_it(resume=True)
        self.assertEqual(first["usage"]["requests"], second["usage"]["requests"])

    def test_interruption_reuses_saved_constructor(self):
        FakeClient.interrupt = True
        with self.assertRaises(KeyboardInterrupt):
            self.run_it()
        directory = self.output / "rocstories"
        before = Client(self.config, directory)
        completed = set(before.results["constructor"])
        self.assertTrue(completed)
        FakeClient.interrupt = False
        self.run_it(resume=True)
        calls = [json.loads(p.read_text(encoding="utf-8")) for p in (directory / "calls").glob("*.json")]
        constructor_ids = [r["id"] for c in calls if c.get("status") == "success" and c["stage"] == "constructor" for r in c["records"]]
        for uid in completed:
            self.assertEqual(constructor_ids.count(uid), 1)

    def test_resume_rejects_modified_source_and_model(self):
        self.run_it()
        self.config["model"] = "different-model"
        with self.assertRaisesRegex(ValueError, "contract changed"):
            self.run_it(resume=True)
        self.config["model"] = "qwen3.7-flash"
        self.input.write_text(self.input.read_text(encoding="utf-8") + "\nnew source", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "contract changed"):
            self.run_it(resume=True)

    def test_rerun_without_resume_preserves_existing_results(self):
        self.run_it()
        path = self.output / "rocstories/claims.jsonl"
        before = path.read_bytes()
        with self.assertRaisesRegex(ValueError, "Existing run"):
            self.run_it()
        self.assertEqual(before, path.read_bytes())

    def test_exhaustion_reports_shortfall(self):
        self.config["target_per_dataset"] = 40
        result = self.run_it()
        self.assertEqual(result["status"], "insufficient_sources")
        self.assertLess(result["accepted"], 40)
        self.assertEqual(result["constructor_completed"], 14)

    def test_rejections_and_duplicates_trigger_replenishment(self):
        # V2 stops as soon as quota is reached; exhaust the fixture to inspect all rejections.
        self.config["target_per_dataset"] = 12
        result = self.run_it()
        self.assertEqual(result["accepted"], 11)
        self.assertEqual(result["rejection_counts"]["CONSTRUCTOR:NO_VERIFIER"], 1)
        self.assertEqual(result["rejection_counts"]["AUDITOR:UNSUPPORTED_FACT"], 1)
        self.assertEqual(result["rejection_counts"]["DUPLICATE_CLAIM_OR_GROUP"], 1)

    def test_quota_increase_reuses_previous_stages(self):
        self.config["target_per_dataset"] = 1
        first = self.run_it()
        self.config["target_per_dataset"] = 8
        result = self.run_it(resume=True)
        self.assertEqual(result["accepted"], 8)
        self.assertGreaterEqual(result["usage"]["requests"], first["usage"]["requests"])

    def test_dry_run_needs_no_key_and_writes_no_claims(self):
        with patch.dict(os.environ, {"DASHSCOPE_API_KEY": ""}):
            result = self.run_it(dry_run=True)
        self.assertEqual(result["status"], "dry_run")
        self.assertFalse((self.output / "rocstories/calls").exists())
        self.assertFalse((self.output / "rocstories/claims.jsonl").exists())

    def test_schema_ids_quote_and_dataset_restrictions(self):
        units, _ = prepare("rocstories", self.input, {}, 42, 2, 18000)
        good = candidate(units[0])
        validate([good], units[:1], "constructor", "rocstories")
        for changed in ({"id": "wrong"}, {"evidence_quote": "not in source"},
                        {"eligible": "true"}, {"verification_basis_type": "unknown"},
                        {"claimant": "B"}, {"claim": ""}):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                validate([{**good, **changed}], units[:1], "constructor", "rocstories")
        with self.assertRaises(ValueError):
            validate([good, good], units, "constructor", "rocstories")
        with self.assertRaises(ValueError):
            validate([{"id": good["id"], "decision": "KEEP", "reason": "UNSUPPORTED_FACT"}], units[:1], "auditor", "rocstories")

    def test_source_inspired_roles_and_protocol_metadata(self):
        units, _ = prepare("rocstories", self.input, {}, 42, 1, 18000)
        receiving = candidate(units[0], "You gave me a book.")
        giving = {**receiving, "claim": "I gave you a book.", "verification_basis": "A gave B a book",
                  "minimal_anchor": "A gave B a book"}
        # Quote remains exact source text; no hardcoded source-entailment/direction check.
        validate([receiving], units, "constructor", "rocstories")
        validate([giving], units, "constructor", "rocstories")
        self.run_it()
        directory = self.output / "rocstories"
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["construction_protocol"], "source_inspired_v2_knowledge_coverage")
        row = json.loads((directory / "claims.full.jsonl").read_text(encoding="utf-8").splitlines()[0])
        self.assertFalse(row["metadata"]["source_is_verified_claim_memory"])

    def cli_fixture(self, status, accepted):
        path = self.root / "config.json"
        # Only runtime fields; do not copy any user's optional credential field.
        cfg = {k: v for k, v in self.config.items() if k == "api_key_env" or "api_key" not in k.lower()}
        path.write_text(json.dumps(cfg), encoding="utf-8")
        directory = self.output / "rocstories"
        directory.mkdir(parents=True, exist_ok=True)
        write = [{"claim_id": str(i), "claim": f"Claim {i}"} for i in range(accepted)]
        (directory / "claims.jsonl").write_text("".join(json.dumps(r) + "\n" for r in write), encoding="utf-8")
        full = [{**r, "dataset": "rocstories", "construction": {"claim_form": "event", "knowledge_basis": "direct_participation", "scenario_tag": "personal_assistance"}} for r in write]
        (directory / "claims.full.jsonl").write_text("".join(json.dumps(r) + "\n" for r in full), encoding="utf-8")
        atomic_json(directory / "summary.json", {"dataset": "rocstories", "status": status, "accepted": accepted})
        return path, {"dataset": "rocstories", "status": status, "accepted": accepted}

    def test_partial_merge_keeps_old_complete_file_and_marks_active_partial(self):
        path, result = self.cli_fixture("insufficient_sources", 2)
        previous = self.output / "rocstories.claims.jsonl"
        previous.write_text("old complete result", encoding="utf-8")
        with patch("run_claims.run_dataset", return_value=result):
            code = main(["--config", str(path), "--datasets", "rocstories"])
        self.assertEqual(code, 2)
        self.assertEqual(previous.read_text(encoding="utf-8"), "old complete result")
        summary = json.loads((self.output / "rocstories.summary.json").read_text(encoding="utf-8"))
        self.assertFalse(summary["complete"])
        self.assertEqual(summary["active_claims_file"], "rocstories.partial.claims.jsonl")

    def test_complete_merge_and_failure_status(self):
        path, result = self.cli_fixture("complete", 3)
        with patch("run_claims.run_dataset", return_value=result):
            self.assertEqual(main(["--config", str(path), "--datasets", "rocstories"]), 0)
        summary_path = self.output / "rocstories.summary.json"
        self.assertTrue(json.loads(summary_path.read_text(encoding="utf-8"))["complete"])
        with patch("run_claims.run_dataset", side_effect=RuntimeError("test failure")):
            with self.assertRaises(RuntimeError):
                main(["--config", str(path), "--datasets", "rocstories", "--resume"])
        failed = json.loads(summary_path.read_text(encoding="utf-8"))
        self.assertEqual(failed["status"], "error")
        self.assertEqual(failed["active_claims_file"], "rocstories.partial.claims.jsonl")


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def save(self, relative, value):
        path = self.root / relative
        atomic_json(path, value)
        return path

    def test_share_aggregates_pair_and_handles_apostrophe(self):
        path = self.save("SHARE.json", {"('ATHENA'S VOICE', 'VANCE')": {"movie": "film", "dialogue": [
            {"session": 1, "Shared memory": ["A met B"], "Mutual event": [], "dialogues": []},
            {"session": 2, "Shared memory": ["A met B"], "Mutual event": [], "dialogues": []}]}})
        units = list(share(path, {}))
        self.assertEqual(len(units), 1)
        self.assertEqual(units[0]["metadata"]["characters"], ["ATHENA'S VOICE", "VANCE"])
        self.assertEqual(len(units[0]["evidence"]), 1)

    def test_msc_groups_sessions_and_deduplicates_history(self):
        record = {"metadata": {"initial_data_id": "same"}, "previous_dialogs": [
            {"dialog": [{"text": "I have a dog"}, {"text": "What breed?"}]}],
            "dialog": [{"text": "Hello again", "id": "Speaker 1"}]}
        for session in (2, 3):
            path = self.root / f"session_{session}/train.txt"
            path.parent.mkdir()
            path.write_text(json.dumps(record) + "\n", encoding="utf-8")
        units = list(msc(self.root, {"split": "train"}))
        self.assertEqual(len(units), 1)
        self.assertEqual(len(units[0]["evidence"]), 3)
        self.assertEqual(units[0]["evidence"][1]["speaker"], "Speaker 2")
        self.assertEqual(len(units[0]["source_files"]), 2)

    def test_tele_ignores_answers_labels_and_paths_in_evidence(self):
        self.save("NEG-1/call/config.json", {"audio_segments": [{"role": "left", "content": "I handle your case"},
            {"role": "right", "content": "Which case?"}], "is_fraud": True,
            "assistant": "MUST NOT APPEAR", "classification": "secret label"})
        unit = list(teleantifraud(self.root, {}))[0]
        evidence = json.dumps(unit["evidence"])
        self.assertNotIn("MUST NOT", evidence)
        self.assertNotIn("secret label", evidence)
        self.assertIn("not_independently_verified", unit["metadata"]["truth_status"])
        self.assertEqual(len(unit["evidence"]), 2)

    def test_dedup_and_excerpt_preserve_whole_turns(self):
        for call in ("one", "two"):
            self.save(f"NEG/{call}/config.json", {"audio_segments": [
                {"role": "left", "content": "x" * 500},
                {"role": "right", "content": "short complete turn"}]})
        units, stats = prepare("teleantifraud", self.root, {}, 42, 50, 140)
        self.assertEqual(len(units), 1)
        self.assertEqual(stats["duplicate_group_or_content"], 1)
        self.assertEqual(units[0]["evidence"][0]["text"], "short complete turn")
        self.assertEqual(units[0]["metadata"]["evidence_scope"], "excerpt")


class HTTPTests(unittest.TestCase):
    def test_stream_rejects_truncation_and_keeps_answer_only(self):
        events = [b'data: {"choices":[{"delta":{"reasoning_content":"secret thinking"},"finish_reason":null}]}\n',
                  b'data: {"choices":[{"delta":{"content":"[]"},"finish_reason":"stop"}]}\n',
                  b'data: {"choices":[],"usage":{"total_tokens":5}}\n', b'data: [DONE]\n']
        content, usage = stream_response(events)
        self.assertEqual(content, "[]")
        self.assertEqual(usage["total_tokens"], 5)
        with self.assertRaises(RetryableError):
            stream_response([b'data: {"choices":[{"delta":{"content":"[]"},"finish_reason":"length"}]}\n'])

    def test_local_http_protocol_cache_retry_and_fatal_errors(self):
        state = {"requests": [], "statuses": [429, 200]}

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                state["requests"].append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                code = state["statuses"].pop(0)
                self.send_response(code)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                if code == 200:
                    self.wfile.write(b'data: {"choices":[{"delta":{"content":"[{\\"id\\":\\"a\\"}]"},"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n')

        server = HTTPServer(("127.0.0.1", 0), Handler)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {"DASHSCOPE_API_KEY": "local-test-key"}):
                config = load_config(ROOT / "config.json")
                config.update(base_url=f"http://127.0.0.1:{server.server_port}/v1", request_attempts=2)
                client = Client(config, Path(temp))
                with patch("llm.time.sleep"):
                    rows = client.generate("constructor", "system", "user", lambda x: None)
                self.assertEqual(rows, [{"id": "a"}])
                body = state["requests"][-1]
                self.assertIs(body["enable_thinking"], True)
                self.assertNotIn("extra_body", body)
                self.assertTrue(body["stream"])
                restored = Client(config, Path(temp))
                self.assertEqual(restored.request_count, 2)
                self.assertIn("a", restored.results["constructor"])
                state["statuses"] = [401]
                with self.assertRaises(FatalAPIError):
                    restored.generate("constructor", "s", "u", lambda x: None)
                self.assertEqual(restored.request_count, 3)
                config["max_requests_per_dataset"] = 3
                with self.assertRaises(RequestLimitError):
                    restored.request("constructor", "s", "u")
                self.assertEqual(len(state["requests"]), 3)
                for path in (Path(temp) / "calls").glob("*.json"):
                    self.assertNotIn("local-test-key", path.read_text(encoding="utf-8"))
        finally:
            server.shutdown()
            server.server_close()
            worker.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
