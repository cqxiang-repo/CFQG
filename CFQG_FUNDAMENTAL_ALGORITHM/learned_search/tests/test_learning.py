from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import torch

from cfqg.action_outcomes import read_jsonl
from cfqg.llm_client import LLMError
from cfqg.utils import read_json, write_json, write_jsonl

from ..afit import AFIT, ActionScorer, MockEncoder, action_texts, family_text, pointwise_loss
from ..analysis import analyze_runs
from ..config import DEFAULT, Settings, download_assets
from ..contracts import DATA_CONTRACTS, SAMPLE_CONTRACT_VERSION, TechnicalError
from ..data import build_dataset, claim_groups, source_hash, split_groups, validate_sample
from ..runtime import BoundedClient, make_decomposer, make_llm, new_trace, run_claim
from ..train import (ActionDataset, collate_actions, evaluate_model, make_scorer, read_checkpoint,
                     load_data_manifest, restore_model, training_loop)
from ..__main__ import collect_output_rows, new_output
from .test_semantics import OfflineCase


def setUpModule():
    torch.set_num_threads(1)


def synthetic_row(cid, i, settings, policy="bfs"):
    return {"sample_id": f"{cid}:{i}:{policy}", "claim_id": cid, "claim": f"Mock claim {cid}",
            "action": {"node": "A went camping with B.", "kind": "situation", "source": "claim_asserted",
                       "roles": {"x": "A", "others": ["B"]}, "path": [{"node_id": "N1", "text": "mock"}],
                       "relation": "xNeed", "relation_definition": {"name": "xNeed", "description": "Synthetic"},
                       "atomic_depth": 0, "attempt_count": 0, "depth_limit": 3, "attempt_limit": 1},
            "families_before": [{"id": "F1", "episode_id": "N1", "episode_scope": "mock camp",
                                 "canonical_target": "Campground identity", "probe_mode": "ATTRIBUTE_VALUE",
                                 "condition": "known trip"}] if i else [],
            "labels": {"new_family": i, "overlap": [1] if i else [], "valid_mask": True},
            "observed_family_ids": ["F1", "F2"] if i else [], "mode": "mock",
            "action_executed": True, "status": "complete", "behavior_policy": policy,
            "source_dataset": "synthetic", "environment_version": settings.environment(True),
            "sample_contract": SAMPLE_CONTRACT_VERSION, "lineage": {"kind": "v2_on_policy"}}


class TestAFIT(OfflineCase):
    def test_shapes_padding_subsets_permutation_and_backward(self):
        torch.manual_seed(1)
        net = AFIT(12, hidden=16, heads=4, ffn=32, head_width=16, dropout=0).eval()
        action, meta = torch.randn(3, 5, 4, 12), torch.rand(3, 5, 2)
        families = torch.randn(3, 4, 12)
        mask = torch.tensor([[False]*4, [True, False, False, False], [True]*4])
        result = net(action, families, meta, mask)
        self.assertEqual(result.novelty.shape, (3, 5))
        self.assertEqual(result.overlap.shape, (3, 5, 4))
        self.assertTrue(result.novelty.isfinite().all())
        empty = net(action[:1], families[:1, :0], meta[:1], mask[:1, :0])
        torch.testing.assert_close(result.novelty[:1], empty.novelty)
        corrupted = families.masked_fill(~mask[..., None], 1e22)
        torch.testing.assert_close(result.novelty, net(action, corrupted, meta, mask).novelty)
        perm = [2, 0, 3, 1]
        other = net(action, families[:, perm], meta, mask[:, perm])
        torch.testing.assert_close(result.novelty, other.novelty)
        torch.testing.assert_close(result.overlap[:, :, perm], other.overlap)
        single = net(action[:, 2:3], families, meta[:, 2:3], mask)
        torch.testing.assert_close(result.novelty[:, 2:3], single.novelty)
        y = torch.ones((3, 5))
        y[2, 3] = float("nan")
        m = torch.ones((3, 5, 4))
        total, novel, overlap = pointwise_loss(result, y, m, y.isfinite(), 0.5)
        self.assertAlmostEqual(float(total.detach()), float(novel.detach()) + 0.5*float(overlap.detach()), places=6)
        total.backward()
        for head in (net.action_fields[0], net.cross, net.family_encoder[0], net.overlap_head[0],
                     net.novel_head[0]):
            self.assertTrue(any(p.grad is not None and torch.count_nonzero(p.grad) for p in head.parameters()))
        self.assertEqual(net.empty_family.grad.shape, (16,))

    def test_batch_cache_and_chunk_equivalence(self):
        settings = Settings()
        row = synthetic_row("M", 1, settings)
        actions = [{**row["action"], "node": f"Mock node {i}"} for i in range(7)]
        pool = [("N"+str(i), "xNeed") for i in range(7)]
        model = AFIT(12, hidden=16, heads=4, ffn=32, head_width=16, dropout=0)
        scorer = ActionScorer(model, MockEncoder(12), 7)
        first = scorer.score(pool, row["claim"], actions, row["families_before"])
        cached = len(scorer.cache.vectors)
        self.assertEqual(len(scorer.projected_families), 1)
        scorer.chunk_size = 2
        second = scorer.score(pool, row["claim"], actions, row["families_before"])
        self.assertEqual(cached, len(scorer.cache.vectors))
        for a, b in zip(first, second, strict=True):
            self.assertAlmostEqual(a["novelty"], b["novelty"], places=6)
            self.assertAlmostEqual(a["overlap"][0], b["overlap"][0], places=6)
        modified = deepcopy(row)
        modified["action"]["node_id"] = "future"
        modified["families_before"][0].update(id="unrelated", episode_id="N99")
        self.assertEqual(action_texts(row["claim"], row["action"]),
                         action_texts(modified["claim"], modified["action"]))
        self.assertEqual(family_text(row["families_before"][0]), family_text(modified["families_before"][0]))


class TestDatasetAndTraining(OfflineCase):
    def prepare(self):
        settings = Settings()
        settings.data["afit"].update(hidden=16, heads=4, ffn=32, head_width=16)
        settings.data["train"].update(epochs=2, patience=2, batch_size=2)
        path, data = self.output / "rows.jsonl", self.output / "dataset"
        rows = [synthetic_row(f"C{j}", i, settings, "bfs" if not i else "dfs")
                for j in range(5) for i in range(2)]
        write_jsonl(path, rows)
        manifest = build_dataset([path], data, settings, "mock")
        return settings, data, manifest

    def test_split_and_unobserved_mask(self):
        settings, data, build = self.prepare()
        self.assertEqual(sum(group["actions"] for group in build["counts"].values()), 10)
        for part in ("train", "validation", "test"):
            rows = read_jsonl(data / f"{part}.jsonl")
            by_id = {row["claim_id"] for row in rows}
            self.assertEqual(len(rows), 2*len(by_id))
            self.assertTrue(all(build["claim_split"][cid] == part for cid in by_id))
        unknown = synthetic_row("unknown", 1, settings)
        unknown.update(status="technical_unknown", action_executed=False,
                       labels={"valid_mask": False, "new_family": None, "overlap": [None]})
        self.assertFalse(validate_sample(unknown))
        self.assertEqual(claim_groups([{"claim_id": "a", "claim": "same"},
                                      {"claim_id": "b", "claim": "same"}]), {"a": "a", "b": "a"})

    def test_legacy_outcome_and_manifest_are_incompatible(self):
        settings, data, manifest = self.prepare()
        row = synthetic_row("C", 1, settings)
        old = dict(row)
        old.pop("sample_contract")
        with self.assertRaisesRegex(ValueError, "Incompatible training sample"):
            validate_sample(old)
        old["sample_contract"] = SAMPLE_CONTRACT_VERSION
        old["lineage"] = {"kind": "legacy_behavior_graph"}
        with self.assertRaisesRegex(ValueError, "Incompatible outcome lineage"):
            validate_sample(old)
        old["lineage"] = {"kind": "projected_legacy_behavior_graph",
                          "projection_version": "wrong", "prefix_replay_version": DATA_CONTRACTS["prefix_replay"]}
        with self.assertRaisesRegex(ValueError, "Incompatible historical projection"):
            validate_sample(old)
        manifest.pop("data_contracts")
        write_json(data / "dataset_manifest.json", manifest)
        with self.assertRaisesRegex(ValueError, "Incompatible dataset contracts"):
            load_data_manifest(settings, data, True)

    def test_semantic_fingerprint_includes_runtime_and_gate_prompts(self):
        from ..config import HERE, files_hash
        first = Settings()
        e2e = Settings(HERE / "configs" / "pilot-e2e.v2.json")
        self.assertFalse(first.data["search"]["challenge_enabled"])
        self.assertTrue(e2e.data["search"]["challenge_enabled"])
        self.assertTrue(all(s.data["search"]["max_expansions"] == 5 for s in (first, e2e)))
        self.assertEqual(e2e.data["search"]["challenge_k"], 3)
        old_environment = first.environment(True)
        self.assertEqual(old_environment, e2e.environment(True))
        contract = first.semantic_contract(True)
        self.assertEqual(contract["prompts"]["family"], contract["ifm"])
        changed = set()

        def simulated_hash(paths):
            paths = tuple(paths)
            base = files_hash(paths)
            return base + "-new" if changed & {path.name for path in paths} else base

        with patch("CFQG_FUNDAMENTAL_ALGORITHM.learned_search.config.files_hash", simulated_hash):
            for name in ("runtime.py", "families.py", "projection.py", "replay.py"):
                changed = {name}
                self.assertNotEqual(first.environment(True), old_environment)
        e2e.data["limits"]["ifm_input_characters"] -= 1
        self.assertNotEqual(e2e.environment(True), old_environment)

    def test_synthetic_train_checkpoint_resume_and_evaluate(self):
        settings, data, manifest = self.prepare()
        train_dir = self.output / "training"
        result = training_loop(settings, data, train_dir, True)
        self.assertEqual(result["epochs"], 2)
        best = train_dir / "best.pt"
        saved = read_checkpoint(best, "cpu")
        model, version = restore_model(best, settings, MockEncoder(24), True)
        self.assertEqual(saved["control"], version)
        state = training_loop(settings, data, train_dir, True, resume=True)
        self.assertEqual(state["best_validation_loss"], result["best_validation_loss"])
        evaluation = evaluate_model(settings, data, best, "test", self.output / "evaluation", True)
        self.assertEqual(evaluation["mode"], "mock")
        self.assertEqual(evaluation["metrics"]["novelty"]["count"], manifest["counts"]["test"]["actions"])
        self.assertIsNotNone(evaluation["metrics"]["novelty"]["auroc"])

    def test_saved_pilot_runs_offline_with_recorded_environment(self):
        settings, dataset, data = self.prepare()
        saved_environment = "a" * 64
        self.assertNotEqual(saved_environment, settings.environment(True))
        data["environment_version"] = saved_environment
        for split in data["split_sha256"]:
            path = dataset / f"{split}.jsonl"
            rows = read_jsonl(path)
            write_jsonl(path, [{**row, "environment_version": saved_environment} for row in rows])
            data["split_sha256"][split] = source_hash(path)
        write_json(dataset / "dataset_manifest.json", data)
        with self.assertRaisesRegex(ValueError, "environment differs"):
            load_data_manifest(settings, dataset, True)

        output = self.output / "saved-train"
        training_loop(settings, dataset, output, True, saved_pilot=True)
        checkpoint = output / "best.pt"
        self.assertEqual(read_checkpoint(checkpoint, "cpu")["control"]["environment_version"], saved_environment)
        with self.assertRaisesRegex(ValueError, "semantic environment"):
            restore_model(checkpoint, settings, MockEncoder(24), True)
        evaluation = evaluate_model(settings, dataset, checkpoint, "test", self.output / "saved-eval",
                                    True, saved_pilot=True)
        self.assertEqual(evaluation["environment_version"], saved_environment)

        path = dataset / "test.jsonl"
        rows = read_jsonl(path)
        rows[0]["environment_version"] = settings.environment(True)
        write_jsonl(path, rows)
        data["split_sha256"]["test"] = source_hash(path)
        write_json(dataset / "dataset_manifest.json", data)
        with self.assertRaisesRegex(ValueError, "mixed environments"):
            load_data_manifest(settings, dataset, True, saved_pilot=True)


class TestRuntime(OfflineCase):
    def test_fgd_ifm_use_separate_endpoint_and_credentials(self):
        default = Settings()
        config = read_json(DEFAULT)
        baseline = read_json(default.resolve(config["baseline_config"]))
        primary, alternate = "primary-fixture-key", "alternate-fixture-key"
        baseline["api"].update(base_url="https://primary.example/v1", api_key=primary,
                               api_key_env="", base_url_env="", extra_headers={"X-Primary": "primary-only"})
        baseline["model"] = dict.fromkeys(baseline["model"], "primary-fixture-model")
        write_json(self.output / "baseline.json", baseline)
        config.update(baseline_config="baseline.json", fgd_ifm_provider="provider.json", allow_real_api=True)
        config_path = self.output / "pilot.json"
        provider_path = self.output / "provider.json"
        write_json(config_path, config)
        provider = {"base_url": "https://alternate.example/v1", "api_key": "",
                    "api_key_env": "CFQG_FIXTURE_MISSING_ALTERNATE", "model": "alternate-fixture-model"}
        write_json(provider_path, provider)
        with self.assertRaisesRegex(ValueError, "Set api_key in provider.json"):
            Settings(config_path).guard_real(confirmed=True)
        provider["api_key"] = alternate
        write_json(provider_path, provider)
        settings = Settings(config_path)
        settings.guard_real(confirmed=True)
        requests = []

        def open_request(request, timeout):
            requests.append(request)
            return BytesIO(json.dumps({"choices": [{"message": {"content": f"{primary} {alternate}"}}]}).encode())

        directory = self.output / "route-trace"
        record = {"claim_id": "MOCK-provider-route", "claim": "We went camping together."}
        with patch("cfqg.llm_client.build_opener", return_value=SimpleNamespace(open=open_request)):
            trace = new_trace(directory, record, settings, False, "afit")
            client = make_llm(settings, trace, False)
            for stage in ("initialization", "decomposition", "family", "expansion", "generation"):
                client.call(stage, "Synthetic prompt", "Synthetic input")
        self.assertEqual(trace.totals["calls"], 5)
        for request, routed in zip(requests, (False, True, True, False, False), strict=True):
            host, key, model = ("alternate", alternate, "alternate-fixture-model") if routed else (
                "primary", primary, "primary-fixture-model")
            self.assertEqual(request.full_url, f"https://{host}.example/v1/chat/completions")
            self.assertEqual(request.get_header("Authorization"), f"Bearer {key}")
            self.assertEqual(json.loads(request.data)["model"], model)
            self.assertEqual(request.has_header("X-primary"), not routed)
        for path in directory.rglob("*.json"):
            self.assertNotIn(primary, path.read_text(encoding="utf-8"))
            self.assertNotIn(alternate, path.read_text(encoding="utf-8"))

    def test_guards_and_input_path_protection(self):
        settings = Settings()
        with self.assertRaisesRegex(ValueError, "Real API"):
            settings.guard_real(True)
        with self.assertRaisesRegex(ValueError, "require --confirm"):
            download_assets(settings, ["fst"], False)
        with self.assertRaisesRegex(ValueError, "independent"):
            new_output(self.output / "sub", [self.output])
        with self.assertRaises(TechnicalError):
            BoundedClient(None, 5).call("fake", "long", "value")

    def test_complete_mock_budget_depth_challenge_and_reports(self):
        settings = Settings()
        settings.data["search"]["challenge_enabled"] = True
        settings.data["search"]["max_atomic_depth"] = 1
        scorer = make_scorer(settings, True)
        claim = {"claim_id": "MOCK-integrated", "claim": "We went camping together last summer."}
        run_dir = self.output / "pilot"
        manifest = run_claim(claim, run_dir, settings, make_decomposer(settings, True), scorer, True)
        self.assertEqual(manifest["status"], "complete", manifest["error"])
        self.assertEqual(manifest["expansion_attempts"], 5)
        self.assertEqual(manifest["search_status"], "complete")
        self.assertEqual(manifest["generation_status"], "family_shortage")
        self.assertEqual(manifest["totals"]["api_requests"], 0)
        self.assertGreater(manifest["challenge_count"], 0)
        steps = read_jsonl(run_dir / "steps.jsonl")
        self.assertEqual(steps[-1]["selection"]["mode"], "scheduled_exploration")
        self.assertEqual(len({tuple(step["action_id"]) for step in steps}), len(steps))
        self.assertTrue(all(step["action"]["atomic_depth"] == 0 for step in steps))
        self.assertTrue(all(step["labels"]["valid_mask"] for step in steps))
        self.assertTrue(all(len(step["pool"]) == len(step["scores"]) for step in steps))
        families = read_json(run_dir / "families.json")
        self.assertEqual(len({f["id"] for f in families}), len(families))
        for challenge in read_jsonl(run_dir / "challenges.jsonl"):
            self.assertTrue(challenge["requires_verifier_confirmation"])
        self.assertEqual(len(collect_output_rows(run_dir, claim, manifest, True)), 5)
        summary = analyze_runs([run_dir], self.output / "report")
        self.assertEqual(summary["api_requests"], 0)
        self.assertGreater(summary["blind_targets"], 0)

    def test_generation_status_and_call_reservation(self):
        from dataclasses import replace
        from ..config import HERE
        from ..mock import MockLLM
        settings = Settings(HERE / "configs" / "pilot-e2e.v2.json")
        search = settings.data["search"]
        search.update(policy="random", challenge_k=1)
        settings.data["limits"]["max_calls"] = 5
        settings.baseline["limits"]["max_logical_calls_per_claim"] = 5
        claim = {"claim_id": "MOCK-generation", "claim": "We went camping together last summer."}

        def run(directory):
            return run_claim(claim, self.output / directory, settings, make_decomposer(settings, True), None, True)

        reserved = run("reserved")
        self.assertEqual(reserved["search_status"], "budget_limited")
        self.assertEqual(reserved["search_stop_reason"], "call_budget")
        self.assertEqual(reserved["expansion_attempts"], 0)
        self.assertEqual(reserved["generation_status"], "success")
        self.assertEqual(reserved["challenge_count"], 1)
        self.assertLessEqual(reserved["totals"]["calls"], 5)

        settings.data["limits"]["max_calls"] = 30
        settings.baseline["limits"]["max_logical_calls_per_claim"] = 30
        original = MockLLM.call
        for reply, status in (("[NO_CHALLENGE]\nreason: fixture\n[/NO_CHALLENGE]", "abstained"),
                              ("invalid generation", "technical_failure")):
            def generation(client, stage, system, user):
                response = original(client, stage, system, user)
                return replace(response, text=reply) if stage == "generation" else response

            with patch.object(MockLLM, "call", generation):
                tested = run(status)
            self.assertEqual(tested["search_status"], "complete")
            self.assertEqual(tested["generation_status"], status)
            self.assertEqual(tested["challenge_count"], 0)
            self.assertEqual(tested["generation_abstention_count"], int(status == "abstained"))
            self.assertEqual(tested["generation_failure_count"], int(status == "technical_failure"))

    def test_call_cap_and_unknown_expansion_status(self):
        settings = Settings()
        settings.data["ifm_format_retry"] = False
        settings.data["limits"]["max_calls"] = 3
        settings.baseline["limits"]["max_logical_calls_per_claim"] = 3
        claim = {"claim_id": "MOCK-budget", "claim": "We went camping together last summer."}
        path = self.output / "limited"
        manifest = run_claim(claim, path, settings, make_decomposer(settings, True),
                             make_scorer(settings, True), True)
        self.assertEqual(manifest["status"], "budget_limited")
        self.assertEqual(manifest["expansion_attempts"], 0)
        self.assertEqual(read_jsonl(path / "steps.jsonl"), [])
        settings = Settings()
        from ..mock import MockLLM
        original = MockLLM.call

        def fail(client, stage, system, user):
            if stage != "expansion":
                return original(client, stage, system, user)
            row = client.trace.begin_call(stage, "synthetic-error", {}, system, user)
            client.trace.finish_call(row, None, "", {}, 0, "fixture")
            raise LLMError("Fixture", row["call_id"])

        with patch.object(MockLLM, "call", fail):
            path = self.output / "failed"
            manifest = run_claim(claim, path, settings, make_decomposer(settings, True),
                                 make_scorer(settings, True), True)
        rows = read_jsonl(path / "steps.jsonl")
        self.assertEqual(manifest["status"], "partial")
        self.assertEqual(manifest["search_status"], "technical_failure")
        self.assertEqual(manifest["generation_status"], "disabled")
        self.assertEqual(manifest["expansion_attempts"], 1)
        self.assertFalse(rows[0]["labels"]["valid_mask"])
        self.assertIsNone(rows[0]["labels"]["new_family"])
        self.assertTrue(rows[0]["action_executed"])
