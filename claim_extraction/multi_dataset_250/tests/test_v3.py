"""Five focused offline checks using at most five synthetic source groups."""
import copy
import io
import json
import os
import sys
import tempfile
import unittest
from collections import Counter
from contextlib import redirect_stderr
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from adapters import DEFAULT_DATASETS, digest, prepare
from claim_coverage import (BUCKETS, counters, coverage_report, prepare_hints, rank_buckets,
                            validate_coverage)
from llm import Client, FatalAPIError, RetryableError, atomic_json, input_ids
from pipeline import (CONSTRUCTION_PROTOCOL, FIELDS, RUN_VERSION, generate, payload,
                      prepare_run, run_dataset, validate, write_jsonl)
from run_claims import load_config, main, merge_outputs
from test_pipeline import candidate
from test_v2 import FakeEncoder, V2Client

ROOT = Path(__file__).resolve().parents[1]


class V3Client(V2Client):
    seen = []
    interrupt = False
    split = False
    failure = None

    def request(self, stage, system, user):
        data = json.loads(user if stage == "dedup" else user.split("\n", 2)[2])
        self.seen.append((stage, copy.deepcopy(data)))
        if self.failure:
            raise self.failure
        if stage == "auditor" and self.interrupt:
            raise KeyboardInterrupt()
        content, path, event = super().request(stage, system, user)
        if stage == "constructor" and self.split and len(data) > 1:
            rows = json.loads(content)
            rows[0]["id"] = "wrong"
            content = event["content"] = json.dumps(rows)
        return content, path, event


class V3Tests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "stories.txt"
        self.source.write_text("\n".join(f"A helped B repair laptop {i}." for i in range(5)), encoding="utf-8")
        self.cfg = load_config(ROOT / "config.json")
        self.cfg.update(target_per_dataset=2, max_source_units=5, batch_size=5, request_attempts=1)
        self.cfg["semantic_dedup"]["enabled"] = False
        self.cfg["datasets"] = {"rocstories": {"path": str(self.source), "split": "train"}}
        self.units = prepare("rocstories", self.source, {"split": "train"}, 42, 5, 18000)[0]
        self.out = self.root / "out"
        V3Client.seen = []
        V3Client.interrupt = V3Client.split = False
        V3Client.failure = None
        env = patch.dict(os.environ, {"DASHSCOPE_API_KEY": "offline-test"})
        env.start()
        self.addCleanup(env.stop)

    def full(self, unit, form="event", scenario="personal_assistance", dataset="rocstories"):
        c = candidate(unit)
        c.update(claim_form=form, scenario_tag=scenario)
        return {"claim_id": unit["source_unit_id"], "claim": c["claim"], "construction": c, "dataset": dataset}

    def test_1_schema_and_configuration(self):
        unit = self.units[0]
        good = candidate(unit)
        for form, claim in (("relation", "I was your school classmate."),
                            ("commitment", "You agreed to lend me your camera."),
                            ("state", "The camera you left with me is still here.")):
            row = {**good, "claim_form": form, "claim": claim, "verification_basis_type": "other"}
            validate([row], [unit], "constructor", "rocstories")
        for change in ({"claim_form": "identity_123"}, {"knowledge_basis": "xxx"},
                       {"scenario_tag": "father"}, {"id": "metadata-id"},
                       {"evidence_quote": "not a source quote"}, {"eligible": 1}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate([{**good, **change}], [unit], "constructor", "rocstories")
        absent = {k: v for k, v in good.items() if k != "scenario_tag"}
        with self.assertRaises(ValueError):
            validate([absent], [unit], "constructor", "rocstories")
        for rows, units in (([good, good], self.units[:2]), ([], [unit])):
            with self.assertRaises(ValueError):
                validate(rows, units, "constructor", "rocstories")
        rejected = dict.fromkeys(FIELDS)
        rejected.update(id=unit["source_unit_id"], eligible=False, reject_reason="NO_PROPOSITION")
        validate([rejected], [unit], "constructor", "rocstories")
        with self.assertRaises(ValueError):
            validate([{**rejected, "claim_form": "event"}], [unit], "constructor", "rocstories")
        for reason in ("NO_CLAIMANT_KNOWLEDGE", "NO_UNSPECIFIED_INFORMATION", "WRONG_COVERAGE_TAG"):
            validate([{"id": unit["source_unit_id"], "decision": "REJECT", "reason": reason}], [unit], "auditor", "rocstories")
        validate_coverage(self.cfg["coverage"], DEFAULT_DATASETS)
        for key, value in (("enabled", 1), ("concentration_share", float("nan")),
                           ("concentration_min_count", True), ("hint_max_groups", 0), ("unknown", 1)):
            settings = {**self.cfg["coverage"], key: value}
            with self.assertRaises(ValueError):
                validate_coverage(settings, DEFAULT_DATASETS)
        bad = copy.deepcopy(self.cfg["coverage"])
        bad["reference_counts"]["msc"]["event"] = True
        with self.assertRaises(ValueError):
            validate_coverage(bad, DEFAULT_DATASETS)

    def test_2_hint_persistence_virtual_scheduling_split_and_payload(self):
        cfg = {**self.cfg, "_run_signature": "test-signature"}
        client = Client(cfg, self.out)
        hints = prepare_hints(self.out, self.units, [], cfg, "rocstories", client)
        self.assertGreater(len({h["preferred_forms"][0] for h in hints.values()}), 1)
        before = {p: p.read_bytes() for p in (self.out / "coverage_hints").glob("*.json")}
        # Crash before request, and constructor completed before acceptance: same saved hints.
        self.assertEqual(hints, prepare_hints(self.out, self.units, [], cfg, "rocstories", client))
        client.results["constructor"][self.units[0]["source_unit_id"]] = candidate(self.units[0])
        self.assertEqual(hints, prepare_hints(self.out, self.units, [self.full(self.units[0])], cfg, "rocstories", client))
        self.assertTrue(all(p.read_bytes() == raw for p, raw in before.items()))
        text = payload("msc", [{**self.units[0], "metadata": {"initial_data_id": "competing-id", "locations": []}}], cfg,
                       coverage_hints=hints)
        self.assertEqual(input_ids("constructor", text), [self.units[0]["source_unit_id"]])
        self.assertNotIn("competing-id", text)
        # Force invalid batch IDs; recursive retries must reuse exactly the saved hint per ID.
        split_dir = self.root / "split"
        split_client = V3Client(cfg, split_dir)
        V3Client.split = True
        generate(split_client, "rocstories", "constructor", self.units, cfg,
                 {"constructor": "offline", "auditor": "offline"}, coverage_hints=hints)
        generate(split_client, "rocstories", "auditor", self.units, cfg,
                 {"constructor": "offline", "auditor": "offline"}, coverage_hints=hints)
        for stage, data in V3Client.seen:
            for row in data:
                if stage == "constructor":
                    self.assertEqual(row["coverage_hint"], hints[row["id"]])
                else:
                    self.assertNotIn("coverage_hint", row)
        self.assertEqual(len(split_client.results["constructor"]), 5)
        path = self.out / "coverage_hints" / (digest(self.units[0]["source_unit_id"]) + ".json")
        saved = json.loads(path.read_text(encoding="utf-8"))
        for bad in ({**saved, "run_signature": "wrong"}, {**saved, "hint": {"preferred_forms": ["bogus"]}}):
            atomic_json(path, bad)
            with self.assertRaises(ValueError):
                prepare_hints(self.out, self.units, [], cfg, "rocstories", client)
        path.unlink()
        with self.assertRaisesRegex(ValueError, "Missing coverage hint"):
            prepare_hints(self.out, self.units, [], cfg, "rocstories", client)
        cfg["coverage"] = {**cfg["coverage"], "enabled": False}
        self.assertEqual(prepare_hints(self.out, self.units, [], cfg, "rocstories", client), {})
        counts = Counter(event=82, relation=10, commitment=6, state_or_other=2)
        rank = rank_buckets(counts, self.cfg["coverage"]["reference_counts"]["rocstories"])
        self.assertLess(rank.index("relation"), rank.index("event"))
        tied = rank_buckets(Counter(), dict.fromkeys(BUCKETS, 1))
        self.assertEqual(tied, list(BUCKETS))

    def test_3_interrupted_constructor_reserve_resume_and_no_hard_quota(self):
        V3Client.interrupt = True
        with self.assertRaises(KeyboardInterrupt):
            run_dataset("rocstories", self.cfg, self.root, self.out, client_factory=V3Client)
        ctor_ids = [r["id"] for stage, rows in V3Client.seen if stage == "constructor" for r in rows]
        self.assertEqual(len(ctor_ids), 5)
        hint_dir = self.out / "rocstories/coverage_hints"
        hint_bytes = {p: p.read_bytes() for p in hint_dir.glob("*.json")}
        V3Client.interrupt = False
        first = run_dataset("rocstories", self.cfg, self.root, self.out, resume=True, client_factory=V3Client)
        strict_path = self.out / "rocstories/claims.jsonl"
        first_rows = strict_path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(first["accepted"], 2)
        self.assertEqual(first["reserve_count"], 3)
        before = len(V3Client.seen)
        self.cfg["target_per_dataset"] = 5
        final = run_dataset("rocstories", self.cfg, self.root, self.out, resume=True, client_factory=V3Client)
        self.assertEqual(len(V3Client.seen), before)
        self.assertEqual(strict_path.read_text(encoding="utf-8").splitlines()[:2], first_rows)
        self.assertEqual(final["coverage"]["claim_form_counts"]["event"], 5)
        self.assertEqual(final["status"], "complete")
        self.assertTrue(final["coverage"]["under_reference"])
        self.assertTrue(all(p.read_bytes() == raw for p, raw in hint_bytes.items()))
        manifest = json.loads((self.out / "rocstories/manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["version"], RUN_VERSION)
        self.assertEqual(manifest["construction_protocol"], CONSTRUCTION_PROTOCOL)
        self.assertEqual(manifest["coverage"], self.cfg["coverage"])
        # Family concentration is a warning, never an equivalence decision.
        report = coverage_report([self.full(u, "relation", "family") for u in self.units],
                                 self.cfg["coverage"], dataset="rocstories")
        self.assertEqual(report["concentrated_groups"][0]["count"], 5)
        self.assertEqual(counters([self.full(u) for u in self.units])[0]["event"], 5)
        for failure in (RetryableError("network unavailable"), FatalAPIError("account rejected")):
            V3Client.failure = failure
            with self.assertRaises(type(failure)):
                run_dataset("rocstories", self.cfg, self.root, self.root / type(failure).__name__, client_factory=V3Client)

    def test_4_four_source_subset_partial_and_report_failures(self):
        summaries = []
        self.cfg["target_per_dataset"] = 1
        for unit, dataset in zip(self.units, DEFAULT_DATASETS):
            row = self.full(unit, dataset=dataset)
            write_jsonl(self.out / dataset / "claims.jsonl", [{"claim_id": row["claim_id"], "claim": row["claim"]}])
            write_jsonl(self.out / dataset / "claims.full.jsonl", [row])
            summaries.append({"dataset": dataset, "status": "complete", "accepted": 1})
        self.assertEqual(merge_outputs(self.out, "all", list(DEFAULT_DATASETS), summaries, self.cfg), 0)
        combined = [json.loads(s) for s in (self.out / "all.claims.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertTrue(all(set(r) == {"claim_id", "claim"} for r in combined))
        report = json.loads((self.out / "all.coverage.json").read_text(encoding="utf-8"))
        self.assertEqual(report["accepted"], 4)
        self.assertEqual(report["reference_proportions"]["event"], .6)
        merge_outputs(self.out, "subset", ["rocstories"], summaries[:1], self.cfg)
        subset = json.loads((self.out / "subset.coverage.json").read_text(encoding="utf-8"))
        self.assertEqual(subset["reference_proportions"]["event"], .68)
        before = (self.out / "all.claims.jsonl").read_bytes()
        self.assertEqual(merge_outputs(self.out, "all", list(DEFAULT_DATASETS), summaries[:1], self.cfg, error="interrupted"), 2)
        partial = json.loads((self.out / "all.coverage.json").read_text(encoding="utf-8"))
        self.assertEqual(partial["missing_datasets"], list(DEFAULT_DATASETS[1:]))
        self.assertIsNone(partial["accepted_by_dataset"]["msc"])
        self.assertEqual(before, (self.out / "all.claims.jsonl").read_bytes())
        with patch("run_claims.coverage_report", side_effect=RuntimeError("coverage unavailable")):
            self.assertEqual(merge_outputs(self.out, "all", list(DEFAULT_DATASETS), summaries, self.cfg), 2)
        failed = json.loads((self.out / "all.summary.json").read_text(encoding="utf-8"))
        self.assertIsNone(failed["coverage_report"])
        self.assertEqual(failed["coverage_status"], "error")
        self.assertTrue(failed["complete"])
        self.assertEqual(before, (self.out / "all.claims.jsonl").read_bytes())
        # Optional cross-source statistics cannot leave the formal summary running.
        cfg_path = self.root / "cfg.json"
        safe = {k: v for k, v in self.cfg.items() if "api_key" not in k.lower() or k == "api_key_env"}
        safe["output_dir"] = str(self.out)
        atomic_json(cfg_path, safe)
        with patch("cross_dataset_report.report", side_effect=RuntimeError("optional report failed")):
            code = main(["--config", str(cfg_path), "--datasets", "rocstories"], client_factory=V3Client)
        self.assertEqual(code, 0)
        summary = json.loads((self.out / "rocstories.summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["status"], "complete")
        self.assertEqual(summary["report_status"], "error")

    def test_5_contract_v2_coverage_disabled_and_dialfact_safeguards(self):
        self.cfg["coverage"]["enabled"] = False
        run_dataset("rocstories", self.cfg, self.root, self.out, client_factory=V3Client)
        directory = self.out / "rocstories"
        self.assertFalse((directory / "coverage_hints").exists())
        original = {p: p.read_bytes() for p in directory.glob("*.json*")}
        self.cfg["coverage"]["reference_counts"]["rocstories"]["relation"] += 1
        with self.assertRaisesRegex(ValueError, "contract changed"):
            prepare_run("rocstories", self.cfg, self.root, self.out, resume=True)
        self.assertTrue(all(p.read_bytes() == raw for p, raw in original.items()))
        manifest_path = directory / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["version"] = "claim_construction_v2"
        atomic_json(manifest_path, manifest)
        before = manifest_path.read_bytes()
        with self.assertRaisesRegex(ValueError, "V2 logs cannot be reused"):
            prepare_run("rocstories", self.cfg, self.root, self.out, resume=True)
        self.assertEqual(before, manifest_path.read_bytes())
        with redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as rejected:
            main(["--datasets", "dialfact", "--dry-run"])
        self.assertEqual(rejected.exception.code, 2)
        self.assertIn("V2 historical", err.getvalue())
        with self.assertRaisesRegex(ValueError, "V2 historical"):
            run_dataset("dialfact", self.cfg, self.root, self.root / "historical", dry_run=True)
        self.assertFalse((self.root / "historical").exists())


if __name__ == "__main__":
    unittest.main()
