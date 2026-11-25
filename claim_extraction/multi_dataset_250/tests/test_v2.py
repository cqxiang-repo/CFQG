import json
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from adapters import AVAILABLE_DATASETS, DEFAULT_DATASETS, prepare
from embedding import VectorCache
from incremental_dedup import AcceptanceState, validate_equivalence
from llm import Client, RequestLimitError, RetryableError, atomic_json
from pipeline import exclusive_lock, payload, run_dataset, validate, write_jsonl
from run_claims import bundle_name, load_config, main
from dialfact import load_units

ROOT = Path(__file__).resolve().parents[1]


class FakeEncoder:
    def __init__(self, mapping=None, revision="test-revision"):
        self.mapping, self.batches, self.fail = mapping or {}, [], False
        self.metadata = {"model": "test-model", "resolved_revision": revision, "dimensions": 3}

    def encode(self, texts):
        self.batches.append(list(texts))
        if self.fail:
            self.fail = False
            raise KeyboardInterrupt()
        return [self.mapping.get(t, [1, 0, 0]) for t in texts]


class V2Client(Client):
    bad_dedup = None

    def request(self, stage, system, user):
        if self.request_count >= self.config["max_requests_per_dataset"]:
            raise RequestLimitError("test request cap")
        self.request_count += 1
        path = self.calls_dir / f"{self.request_count:07d}.json"
        event = {"stage": stage, "status": "started"}
        atomic_json(path, event)
        data = json.loads(user) if stage == "dedup" else json.loads(user.split("\n", 2)[2])
        if stage == "dedup":
            duplicates = {frozenset(x) for x in self.config.get("_test_duplicates", [])}
            records = [{"pair_id": p["pair_id"], "decision": "DUPLICATE" if frozenset((p["claim1"], p["claim2"])) in duplicates else "DISTINCT",
                        "reason": "test equivalence judgment"} for p in data]
            if self.bad_dedup == "missing":
                records = records[:-1]
            elif self.bad_dedup == "illegal":
                records[0]["decision"] = "MAYBE"
            elif self.bad_dedup == "empty_reason":
                records[0]["reason"] = ""
            event["pairs"] = data
        elif stage == "constructor":
            records = []
            for source in data:
                text = self.config.get("_test_claims", {}).get(source["id"], "You helped me with " + source["id"])
                record = {"id": source["id"], "eligible": True, "claimant": "A", "verifier": "B",
                    "relation": "B helped A", "verification_basis_type": "shared_history",
                    "verification_basis": "B helped A", "minimal_anchor": "B helped A", "claim": text,
                    "evidence_quote": source["evidence"][0]["text"], "reject_reason": None}
                if source["id"].startswith("DialFact"):
                    record["construction_mode"] = "direct"
                records.append(record)
        else:
            records = [{"id": r["id"], "decision": "KEEP", "reason": "OK"} for r in data]
        event.update(content=json.dumps(records), usage={"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15})
        return json.dumps(records), path, event


class IncrementalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.input = self.root / "stories.txt"
        self.input.write_text("\n".join(f"A interacted with B in scenario {i}." for i in range(8)), encoding="utf-8")
        self.config = load_config(ROOT / "config.json")
        self.config.update(target_per_dataset=2, max_source_units=50, batch_size=5, request_attempts=1,
                           output_dir=str(self.root / "out"), max_requests_per_dataset=100)
        self.config["datasets"] = {"rocstories": {"path": str(self.input), "split": "train"}}
        self.config["semantic_dedup"].update(enabled=True, threshold=.85, dedup_batch_size=2)
        self.output = self.root / "out"
        self.encoder = FakeEncoder()
        self.units = prepare("rocstories", self.input, {"split": "train"}, 42, 50, 18000)[0]
        self.env = patch.dict(os.environ, {"DASHSCOPE_API_KEY": "test-key"})
        self.env.start()
        self.addCleanup(self.env.stop)
        V2Client.bad_dedup = None

    def claims(self, claims):
        self.config["_test_claims"] = {u["source_unit_id"]: c for u, c in zip(self.units, claims)}

    def run_it(self, **kwargs):
        return run_dataset("rocstories", self.config, self.root, self.output,
                           client_factory=V2Client, encoder=self.encoder, **kwargs)

    def rows(self):
        return [json.loads(x) for x in (self.output / "rocstories/claims.jsonl").read_text(encoding="utf-8").splitlines()]

    def calls(self, stage):
        return [r for p in sorted((self.output / "rocstories/calls").glob("*.json"))
                if (r := json.loads(p.read_text(encoding="utf-8")))["stage"] == stage]

    def save_config(self):
        path = self.root / "config.json"
        safe = {k: v for k, v in self.config.items() if "api_key" not in k.lower() or k == "api_key_env"}
        atomic_json(path, safe)
        return path

    def test_semantic_rejection_consumes_reserve_to_reach_quota(self):
        a, b, c = "I helped you fix a computer.", "I helped you repair a computer.", "We hiked together."
        self.claims([a, b, c])
        self.config["_test_duplicates"] = [[a, b]]
        self.encoder.mapping[c] = [0, 1, 0]
        result = self.run_it()
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["semantic_duplicates"], 1)
        self.assertEqual([r["claim"] for r in self.rows()], [a, c])
        self.assertEqual(len(self.calls("constructor")), 1)
        self.assertEqual(len(self.calls("dedup")), 1)

    def test_exact_and_empty_do_not_encode_or_request_equivalence(self):
        self.claims(["!!!", "We hiked.", "we hiked!", "We cooked."])
        self.encoder.mapping["We cooked."] = [0, 1, 0]
        result = self.run_it()
        self.assertEqual(result["empty_normalized_claims"], 1)
        self.assertEqual(result["literal_duplicates"], 1)
        self.assertFalse(self.calls("dedup"))
        self.assertNotIn("!!!", sum(self.encoder.batches, []))
        self.assertNotIn("we hiked!", sum(self.encoder.batches, []))

    def test_high_similarity_distinct_direction_negation_modality_are_kept(self):
        self.claims(["I gave you a book.", "You gave me a book.", "I did not call you.", "I wanted to buy you a book."])
        self.config["target_per_dataset"] = 4
        result = self.run_it()
        self.assertEqual(result["accepted"], 4)
        self.assertEqual(result["dedup"]["completed_comparisons"], 6)

    def test_chain_never_uses_rejected_sample_as_neighbor(self):
        a, b, c = "Claim A", "Claim B", "Claim C"
        self.claims([a, b, c])
        self.encoder.mapping = {a: [1, 0, 0], b: [.9, .43589, 0], c: [.7, .714143, 0]}
        self.config["_test_duplicates"] = [[a, b], [b, c]]
        self.run_it()
        self.assertEqual([r["claim"] for r in self.rows()], [a, c])
        self.assertEqual(len(self.calls("dedup")), 1)

    def test_all_threshold_neighbors_checked_without_top_k_truncation(self):
        self.claims(["A claim", "B claim", "C claim", "D claim", "E claim"])
        self.config["target_per_dataset"] = 4
        self.config["_test_duplicates"] = [["C claim", "D claim"]]
        self.run_it()
        pairs = [p for call in self.calls("dedup") for p in call["pairs"] if p["claim2"] == "D claim"]
        self.assertEqual({p["claim1"] for p in pairs}, {"A claim", "B claim", "C claim"})
        self.assertNotIn("D claim", [r["claim"] for r in self.rows()])

    def test_fallback_retrieves_low_similarity_neighbors(self):
        self.claims(["First claim", "Second claim"])
        self.encoder.mapping["Second claim"] = [0, 1, 0]
        self.config["semantic_dedup"]["top_k_fallback"] = 3
        self.run_it()
        self.assertEqual(len(self.calls("dedup")), 1)

    def test_invalid_or_missing_judgments_never_default_accept(self):
        self.claims(["First claim", "Second claim"])
        for mode in ("missing", "illegal", "empty_reason"):
            with self.subTest(mode=mode):
                self.output = self.root / mode
                V2Client.bad_dedup = mode
                with self.assertRaises(RetryableError):
                    self.run_it()
                self.assertEqual(len(self.rows()), 1)
                summary = json.loads((self.output / "rocstories/summary.json").read_text(encoding="utf-8"))
                self.assertEqual(summary["status"], "error")

    def test_interrupted_encoding_reuses_constructor_auditor(self):
        self.encoder.fail = True
        with self.assertRaises(KeyboardInterrupt):
            self.run_it()
        self.run_it(resume=True)
        self.assertEqual(len(self.calls("constructor")), 1)
        self.assertEqual(len(self.calls("auditor")), 1)
        self.assertEqual(len(self.rows()), 2)

    def test_successful_pair_reused_after_crash_before_or_after_event_write(self):
        self.claims(["First claim", "Second claim"])
        import incremental_dedup
        real_atomic = incremental_dedup.atomic_json
        for after in (False, True):
            with self.subTest(after=after):
                self.output = self.root / str(after)
                fired = [False]

                def crash(path, value):
                    is_second = path.parent.name == "dedup_events" and value.get("source_unit_id") == self.units[1]["source_unit_id"]
                    if is_second and not fired[0]:
                        fired[0] = True
                        if after:
                            real_atomic(path, value)
                        raise KeyboardInterrupt()
                    return real_atomic(path, value)

                with patch("incremental_dedup.atomic_json", side_effect=crash):
                    with self.assertRaises(KeyboardInterrupt):
                        self.run_it()
                count = len(self.calls("dedup"))
                self.run_it(resume=True)
                self.assertEqual(len(self.calls("dedup")), count)
                self.assertEqual([r["claim"] for r in self.rows()], ["First claim", "Second claim"])

    def test_target_increase_consumes_reserve_without_regeneration(self):
        self.config["target_per_dataset"] = 1
        first = self.run_it()
        self.assertEqual(first["reserve_count"], 4)
        before = len(self.encoder.batches)
        self.config["target_per_dataset"] = 3
        self.run_it(resume=True)
        self.assertEqual(len(self.calls("constructor")), 1)
        self.assertEqual(len(self.calls("auditor")), 1)
        self.assertEqual(len(self.encoder.batches), before)
        self.assertEqual(len(self.rows()), 3)
        self.config["target_per_dataset"] = 2
        with self.assertRaisesRegex(ValueError, "Cannot decrease"):
            self.run_it(resume=True)

    def test_budget_and_source_exhaustion_report_partial(self):
        self.config["max_requests_per_dataset"] = 2
        result = self.run_it()
        self.assertEqual(result["status"], "budget_exhausted")
        self.assertEqual(result["accepted"], 1)
        self.config["max_requests_per_dataset"] = 100
        self.config["target_per_dataset"] = 20
        result = self.run_it(resume=True)
        self.assertEqual(result["status"], "insufficient_sources")
        self.assertEqual(result["accepted"], 8)

    def test_forget_resume_wrong_contract_or_locked_run_never_changes_summary(self):
        path = self.save_config()
        main(["--config", str(path), "--datasets", "rocstories"], encoder_factory=lambda _: self.encoder, client_factory=V2Client)
        summary = self.output / "rocstories.summary.json"
        before = summary.read_bytes()
        with self.assertRaisesRegex(ValueError, "Existing run"):
            main(["--config", str(path), "--datasets", "rocstories"], encoder_factory=lambda _: self.encoder, client_factory=V2Client)
        self.assertEqual(before, summary.read_bytes())
        with exclusive_lock(self.output / "rocstories"):
            with self.assertRaises(RuntimeError):
                main(["--config", str(path), "--datasets", "rocstories", "--resume"], encoder_factory=lambda _: self.encoder, client_factory=V2Client)
        self.assertEqual(before, summary.read_bytes())
        self.config["semantic_dedup"]["threshold"] = .9
        path = self.save_config()
        with self.assertRaisesRegex(ValueError, "contract changed"):
            main(["--config", str(path), "--datasets", "rocstories", "--resume"], encoder_factory=lambda _: self.encoder, client_factory=V2Client)
        self.assertEqual(before, summary.read_bytes())

    def test_corrupt_vector_cache_recomputed_and_revision_change_rejected(self):
        self.run_it()
        directory = self.output / "rocstories/vectors"
        cache = VectorCache(directory, self.encoder)
        cache_file = directory / (cache.key(self.rows()[0]["claim"]) + ".json")
        cache_file.write_text("corrupt", encoding="utf-8")
        cache = VectorCache(directory, self.encoder)
        cache.ensure([r["claim"] for r in self.rows()])
        self.assertTrue(cache_file.read_text(encoding="utf-8").startswith("{"))
        self.encoder.metadata["resolved_revision"] = "different-revision"
        with self.assertRaisesRegex(ValueError, "contract changed"):
            self.run_it(resume=True)

    def test_pilot_attempt_limit_not_acceptance_target(self):
        self.config["pilot_source_limit"] = 5
        self.config["target_per_dataset"] = 1
        result = self.run_it()
        self.assertEqual(result["status"], "pilot_complete")
        self.assertFalse(result["complete"])
        self.assertEqual(result["source_attempts"], 5)
        self.assertEqual(result["accepted"], 5)
        self.assertEqual(result["construction_mode_counts"], {"not_applicable": 5})

    def test_missing_embedding_dependency_is_not_silently_disabled(self):
        from embedding import LocalEncoder
        with patch.dict(sys.modules, {"sentence_transformers": None}):
            with self.assertRaisesRegex(RuntimeError, "Semantic dedup is enabled"):
                LocalEncoder(self.config["semantic_dedup"])

    def test_source_budget_increase_preserves_contract_and_order(self):
        self.config.update(max_source_units=3, target_per_dataset=3)
        self.run_it()
        old = [r["claim_id"] for r in self.rows()]
        self.config.update(max_source_units=8, target_per_dataset=6)
        result = self.run_it(resume=True)
        self.assertEqual(result["accepted"], 6)
        self.assertEqual([r["claim_id"] for r in self.rows()][:3], old)

    def test_v1_manifest_and_vector_contract_mismatch_never_resume(self):
        self.run_it()
        manifest_path = self.output / "rocstories/manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["version"] = "v1"
        atomic_json(manifest_path, manifest)
        before = (self.output / "rocstories/claims.jsonl").read_bytes()
        with self.assertRaisesRegex(ValueError, "contract changed"):
            self.run_it(resume=True)
        self.assertEqual(before, (self.output / "rocstories/claims.jsonl").read_bytes())

    def test_one_encoder_per_invocation_and_cross_source_report_only(self):
        share_file = self.root / "SHARE.json"
        atomic_json(share_file, {"('A', 'B')": {"movie": "example", "dialogue": [{"session": 1,
            "Shared memory": ["A and B cooked together."], "Mutual event": [], "dialogues": []}]}})
        self.config["datasets"]["share"] = {"path": str(share_file)}
        self.config["target_per_dataset"] = 1
        share_unit = prepare("share", share_file, {}, 42, 50, 18000)[0][0]
        self.config["_test_claims"] = {self.units[0]["source_unit_id"]: "We cooked together.", share_unit["source_unit_id"]: "We cooked together."}
        path = self.save_config()
        factory = unittest.mock.Mock(return_value=self.encoder)
        code = main(["--config", str(path), "--datasets", "rocstories", "share"], encoder_factory=factory, client_factory=V2Client)
        self.assertEqual(code, 0)
        factory.assert_called_once()
        cross = json.loads((self.output / "rocstories_share.cross_dataset_summary.json").read_text(encoding="utf-8"))
        self.assertEqual(cross["policy"], "report_only")
        self.assertEqual(cross["exact_surface_pairs"], 1)
        self.assertEqual(len(self.rows()), 1)
        self.assertFalse(self.calls("dedup"))

    def test_main_budget_outputs_partial_and_never_marks_complete(self):
        self.config["max_requests_per_dataset"] = 2
        path = self.save_config()
        code = main(["--config", str(path), "--datasets", "rocstories"], encoder_factory=lambda _: self.encoder, client_factory=V2Client)
        self.assertEqual(code, 2)
        summary = json.loads((self.output / "rocstories.summary.json").read_text(encoding="utf-8"))
        self.assertFalse(summary["complete"])
        self.assertEqual(summary["active_claims_file"], "rocstories.partial.claims.jsonl")

    def test_no_semantic_dedup_is_a_visible_separate_contract(self):
        self.config["semantic_dedup"]["enabled"] = False
        result = self.run_it()
        self.assertFalse(result["semantic_dedup_enabled"])
        self.assertEqual(result["semantic_check_scope"], "not performed")
        self.config["semantic_dedup"]["enabled"] = True
        with self.assertRaisesRegex(ValueError, "contract changed"):
            self.run_it(resume=True)

    def test_dedup_http_stage_uses_its_model_thinking_and_durable_contract(self):
        cfg = self.config
        cfg["semantic_dedup"].update(dedup_model="dedup-model", dedup_thinking=False)
        record = {"pair_id": "pair-1", "decision": "DISTINCT", "reason": "different directions"}
        event = {"choices": [{"index": 0, "delta": {"content": json.dumps([record])}, "finish_reason": "stop"}]}
        stream = ("data: " + json.dumps(event) + "\n\ndata: [DONE]\n\n").encode("utf-8")
        directory = self.root / "http-client"
        client = Client(cfg, directory)
        with patch("llm.urllib.request.urlopen", return_value=io.BytesIO(stream)) as transport:
            client.generate("dedup", "system", json.dumps([{"pair_id": "pair-1"}]),
                lambda rows: validate_equivalence(rows, [{"pair_id": "pair-1"}]))
        body = json.loads(transport.call_args.args[0].data)
        self.assertEqual(body["model"], "dedup-model")
        self.assertIs(body["enable_thinking"], False)
        restored = Client(cfg, directory)
        self.assertIn("pair-1", restored.results["dedup"])
        self.assertEqual(restored.usage()["stages"]["dedup"]["unique_inputs"], 1)
        cfg["semantic_dedup"]["threshold"] = .9
        with self.assertRaisesRegex(ValueError, "Incompatible dedup judgment cache"):
            Client(cfg, directory)


class DialFactTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def record(self, uid, label="personal", context_id="context-1", response="We watched it together.", context=None):
        return {"id": uid, "context_id": context_id, "type_label": label, "response_label": "NOT ENOUGH INFO",
                "data_type": "generated", "context": context or ["Do you remember our movie night?"],
                "response": response, "evidence_list": ["WIKIPEDIA_MUST_NOT_REACH_CONSTRUCTOR"]}

    def save(self, valid, test=()):
        write_jsonl(self.root / "valid_split.jsonl", valid)
        write_jsonl(self.root / "test_split.jsonl", test)

    def test_only_personal_context_grouping_and_labels_are_trace_only(self):
        self.save([self.record("p1", " Personal "), self.record("p2", "PERSONAL"),
                   self.record("f1", "factual"), {**self.record("f2", "factual"), "response_label": "SUPPORTS"}],
                  [self.record("p3", context_id="different-id")])
        units, stats = load_units(self.root, {})
        self.assertEqual(stats["personal_records"], 3)
        self.assertEqual(len(units), 1)
        self.assertEqual(stats["cross_split_normalized_context_overlap"], 1)
        config = load_config(ROOT / "config.json")
        data = payload("dialfact", units, config)
        self.assertNotIn("WIKIPEDIA_MUST_NOT_REACH_CONSTRUCTOR", data)
        self.assertNotIn("NOT ENOUGH INFO", data)
        self.assertIn("NOT ENOUGH INFO", json.dumps(units[0]["metadata"]))
        self.assertEqual(units[0]["metadata"]["response_strategy"], "separate_alternative_responses_not_consecutive_dialogue")

    def test_unknown_label_missing_field_and_wrong_context_type_fail(self):
        for change in ({"type_label": "unknown"}, {"context": "not a list"}):
            self.save([{**self.record("bad"), **change}])
            with self.assertRaises(ValueError):
                load_units(self.root, {})
        record = self.record("missing")
        del record["response"]
        self.save([record])
        with self.assertRaises(ValueError):
            load_units(self.root, {})

    def test_explicit_construction_mode_and_verbatim_quote(self):
        self.save([self.record("p1")])
        unit = load_units(self.root, {})[0][0]
        candidate = {"id": unit["source_unit_id"], "eligible": True, "claimant": "A", "verifier": "B",
            "relation": "shared movie night", "verification_basis_type": "shared_history", "verification_basis": "shared movie night",
            "minimal_anchor": "A and B watched a movie", "claim": "We watched a movie together.",
            "evidence_quote": unit["evidence"][0]["text"], "reject_reason": None, "construction_mode": "direct"}
        validate([candidate], [unit], "constructor", "dialfact")
        for mode in (None, "guessed"):
            with self.assertRaises(ValueError):
                validate([{**candidate, "construction_mode": mode}], [unit], "constructor", "dialfact")

    def test_default_four_and_five_source_bundles_are_distinct(self):
        self.assertEqual(DEFAULT_DATASETS, ("rocstories", "share", "msc", "teleantifraud"))
        self.assertIn("dialfact", AVAILABLE_DATASETS)
        self.assertEqual(bundle_name(list(DEFAULT_DATASETS)), "all")
        self.assertEqual(bundle_name(list(AVAILABLE_DATASETS)), "all_five")
        self.assertEqual(bundle_name(["dialfact"], True), "pilot_dialfact")

    def test_dialfact_pilot_caps_unique_contexts_and_reports_declared_modes(self):
        self.save([self.record(f"p{i}", context_id=f"context-{i}", context=[f"We discussed topic {i}."]) for i in range(8)])
        config = load_config(ROOT / "config.json")
        config.update(target_per_dataset=1, max_source_units=20, pilot_source_limit=3, request_attempts=1)
        config["datasets"] = {"dialfact": {"path": str(self.root), "splits": ["valid", "test"]}}
        config["semantic_dedup"]["enabled"] = True
        output = self.root / "pilot"
        with patch.dict(os.environ, {"DASHSCOPE_API_KEY": "test-key"}):
            result = run_dataset("dialfact", config, self.root, output, client_factory=V2Client, encoder=FakeEncoder())
        self.assertEqual(result["source_attempts"], 3)
        self.assertEqual(result["construction_mode_counts"], {"direct": 3})
        self.assertTrue(result["pilot_complete"])
        self.assertTrue((output / "dialfact/pilot_report.json").exists())
        self.assertEqual(result["source_stats"]["dialfact_survey"]["personal_records"], 8)


if __name__ == "__main__":
    unittest.main()
