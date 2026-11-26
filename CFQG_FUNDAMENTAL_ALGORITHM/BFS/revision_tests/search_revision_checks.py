import contextlib
import copy
import hashlib
import io
import json
from pathlib import Path
import random
import shutil
import tempfile
import unittest
from unittest.mock import patch

from cfqg.action_outcomes import attribute_families, export_action_outcomes, read_jsonl, step_family_metrics
from cfqg.analyze_search import analyze_search
from cfqg.claim_splits import freeze_claim_splits
from cfqg.cli import main as run_cli
from cfqg.config import ConfigError, api_settings, load_config, validate
from cfqg.costs import usage_numbers
from cfqg.graph_store import GraphStore
from cfqg.llm_client import BudgetExhausted, LLMClient
from cfqg.logging import TraceRecorder, add_totals
from cfqg.mock import mock_response
from cfqg.pipeline import run_claim
from cfqg.policies import ACTION_SAMPLING, make_policy
from cfqg.prompts import PromptLibrary
from cfqg.registry import Registry
from cfqg.replay import reconstruct, replay_prefix
from cfqg.shared_initial import load_shared_states, prepare_initial_states, verify_shared_state
from cfqg.utils import core_code_digest, digest, read_json, write_json, write_jsonl

from status_local_checks import StatusLocalChecks

ROOT = Path(__file__).resolve().parents[1]


class SearchRevisionChecks(StatusLocalChecks, unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="cfqg-revision-")
        self.addCleanup(self.temp.cleanup)
        self.work = Path(self.temp.name)
        self.cfg = copy.deepcopy(load_config(ROOT / "config.search.example.json"))
        self.cfg["search"].update(max_expansion_calls=3, max_atomic_depth=2, checkpoints=[0, 1, 2, 3])
        self.cfg["decomposition"]["max_calls_per_claim"] = 4
        self.cfg["logging"]["console_progress"] = False
        self.cfg["feasibility"].update(use_cache=False, cache_path=str(self.work / "cache"))
        self.cfg["api"].update(api_key="unit-secret-only", api_key_env="CFQG_REVISION_KEY_UNUSED", base_url_env="CFQG_REVISION_URL_UNUSED")
        self.cfg["model"] = dict.fromkeys(self.cfg["model"], "unit-model")
        self.record = {"claim_id": "REVISION", "claim": "I helped you revise your paper."}
        self.registry = Registry(ROOT / "config/atomic_registry.json")
        self.prompts = PromptLibrary(ROOT / "prompts")

    def cfg_policy(self, name):
        cfg = copy.deepcopy(self.cfg)
        cfg["search"].update(policy=name, action_sampling=ACTION_SAMPLING[name])
        return cfg

    def run_mock(self, name="run", cfg=None, shared=None):
        return run_claim(self.record, cfg or self.cfg, self.work / name, 42, True, shared_initial=shared)

    def prepare(self):
        path = self.work / "claims.jsonl"
        write_jsonl(path, [self.record])
        prepare_initial_states(self.cfg, path, self.work / "shared", True)
        return load_shared_states(self.work / "shared", [self.record], self.cfg, self.registry, self.prompts, True)[0][self.record["claim_id"]]

    def test_T01_random_preserves_global_action_distribution(self):
        pool = [("N1", "a"), ("N1", "b"), ("N2", "a")]
        actual, expected = random.Random(42), random.Random(42)
        policy = make_policy("random")
        for _ in range(6):
            self.assertEqual(policy.select_action(None, pool, [], actual), expected.choice(pool))
        self.assertEqual(actual.getstate(), expected.getstate())
        self.assertEqual(policy.last_tie_pool, pool)
        self.assertIsNone(policy.last_frontier)

    def test_T02_bfs_seeded_relation_ties(self):
        graph = GraphStore()
        graph.add_node(text="root", kind="situation")
        graph.add_node(text="other", kind="entity")
        pool = [("N1", "a"), ("N1", "b"), ("N1", "c"), ("N2", "x")]
        choices = set()
        for seed in range(12):
            policy = make_policy("bfs")
            actual = policy.select_action(graph, pool, [], random.Random(seed))
            self.assertEqual(actual, random.Random(seed).choice(pool[:3]))
            self.assertEqual(policy.last_frontier, ["N1", "N2"])
            choices.add(actual)
        self.assertGreater(len(choices), 1)

    def test_T03_dfs_branch_and_parent_backtracking(self):
        graph = GraphStore()
        graph.add_node(text="root", kind="situation")
        policy, rng = make_policy("dfs"), random.Random(1)
        first = policy.select_action(graph, [("N1", "a"), ("N1", "b")], [], rng)
        graph.add_node(text="child", kind="situation", atomic_depth=1)
        other = "b" if first[1] == "a" else "a"
        self.assertEqual(policy.select_action(graph, [("N1", other), ("N2", "x")], [], rng), ("N2", "x"))
        self.assertEqual(policy.select_action(graph, [("N1", other)], [], rng), ("N1", other))
        self.assertEqual(policy.snapshot()["frontier"], ["N1"])

    def test_T04_failures_none_count_without_fake_nodes(self):
        self.check_status_and_local_matrix()
        count = 0
        def fixture(stage, user, cid):
            nonlocal count
            if stage == "expansion":
                count += 1
                if count == 1:
                    return "[NO_EXPANSION]\nreason: none\n[/NO_EXPANSION]"
                if count == 2:
                    return "bad format"
                raise OSError("synthetic request failure")
            return mock_response(stage, user, cid)
        with patch("cfqg.mock.mock_response", side_effect=fixture):
            result = self.run_mock()
        self.assertEqual(result["atomic_attempts"], 3)
        self.assertEqual(result["totals"]["calls_by_stage"]["expansion"], 3)
        rows = read_jsonl(self.work / "run/action_outcomes.jsonl")
        self.assertEqual([r["outcome"] for r in rows[1:]], ["no_tail", "failed", "failed"])
        self.assertTrue(all(not row["new_atomic_node_ids"] for row in rows))
        self.assertTrue(all(row["marginal_family_gain"] is None for row in rows))

    def test_T05_atomic_and_graph_depth_are_distinct(self):
        graph = GraphStore()
        root = graph.add_node(text="A revised a paper.", kind="situation")
        entity = graph.add_node(text="a paper", kind="entity", atomic_depth=0)
        graph.add_edge(root.id, entity.id, "entity_reference", "entity_reference", 0)
        child = graph.add_node(text="A wrote a note.", kind="situation", atomic_depth=1)
        graph.add_edge(entity.id, child.id, "ObjectUse", "atomic", 1)
        self.assertEqual(entity.atomic_depth, 0)
        self.assertEqual(len(graph.path(child.id)) - 1, 2)
        self.assertEqual(child.atomic_depth, 1)
        child.atomic_depth = 3
        self.assertFalse(self.registry.eligible(child, self.registry.by_name["Causes"], 3))

    def test_T06_config_budgets_logging_and_empty_frontier(self):
        for checkpoints in ([0, 1, 1], [-1], [0, 4], [2, 1]):
            cfg = copy.deepcopy(self.cfg)
            cfg["search"]["checkpoints"] = checkpoints
            with self.assertRaises(ConfigError):
                validate(cfg)
        for cap in (False, 0, -1, "3"):
            cfg = copy.deepcopy(self.cfg)
            cfg["limits"]["max_logical_calls_per_claim"] = cap
            with self.assertRaises(ConfigError):
                validate(cfg)
        cfg = copy.deepcopy(self.cfg)
        cfg["decomposition"]["max_calls_per_claim"] = 3
        with self.assertRaises(ConfigError):
            validate(cfg)
        cfg = copy.deepcopy(self.cfg)
        cfg["logging"]["record_usage"] = False
        with self.assertRaises(ConfigError):
            validate(cfg)
        with patch.object(Registry, "legal_actions", return_value=[]):
            result = self.run_mock()
        self.assertEqual(result["atomic_attempts"], 0)
        self.assertEqual(result["search_stop_reason"], "empty_frontier")
        self.assertEqual(len(read_jsonl(self.work / "run/action_outcomes.jsonl")), 1)

    def test_T07_shared_graph_objective_and_immutable_preparation(self):
        saved = self.prepare()
        before = {p: p.read_bytes() for p in (self.work / "shared").rglob('*') if p.is_file()}
        graphs, objectives, results = [], [], []
        for policy in ACTION_SAMPLING:
            result = self.run_mock(policy, self.cfg_policy(policy), saved)
            results.append(result)
            initial = read_json(self.work / policy / "graph_initial.json")
            graphs.append(digest(initial["graph"]))
            objectives.append(result["predicted_objective"])
            self.assertEqual(result["shared_initial_hash"], saved["state_hash"])
            self.assertNotIn("initialization", result["totals"]["calls_by_stage"])
        self.assertEqual(len(set(graphs)), 1)
        self.assertEqual(len(set(objectives)), 1)
        analysis = analyze_search([self.work/name for name in ACTION_SAMPLING], self.work/"paired_analysis")
        self.assertEqual(analysis["paired_claim_count"], 1)
        self.assertEqual(analysis["fatal_errors"], 0)
        self.assertEqual(analysis["actual_shared_initial_totals_once"]["calls"], 2)
        self.assertEqual(analysis["actual_all_attempts_and_shared_once"]["calls"], sum(r["totals"]["calls"] for r in results)+2)
        prepare_initial_states(self.cfg, self.work / "claims.jsonl", self.work / "shared", True)
        self.assertTrue(all(path.read_bytes() == raw for path, raw in before.items()))

    def test_T08_shared_mismatch_rejected_before_attempt(self):
        saved = self.prepare()
        bad = copy.deepcopy(saved)
        bad["graph"]["nodes"][0]["text"] = "tampered"
        with self.assertRaises(ValueError):
            self.run_mock("bad_hash", shared=bad)
        self.assertFalse((self.work / "bad_hash").exists())
        cfg = copy.deepcopy(self.cfg)
        cfg["model"]["decomposition"] = "different-model"
        with self.assertRaises(ValueError):
            self.run_mock("bad_model", cfg, saved)
        with self.assertRaises(ValueError):
            verify_shared_state(saved, {**self.record, "claim": "Different."}, self.cfg, self.registry, self.prompts, True)
        state_path = next((self.work / "shared").glob("claims/*/initial_state.json"))
        state_path.unlink()
        with self.assertRaises(OSError):
            load_shared_states(self.work / "shared", [self.record], self.cfg, self.registry, self.prompts, True)

    def test_T09_shared_logical_cost_and_decomposition_budget(self):
        saved = self.prepare()
        result = self.run_mock(shared=saved)
        self.assertEqual(result["logical_totals"]["calls"], result["totals"]["calls"] + 2)
        self.assertLessEqual(result["logical_totals"]["calls_by_stage"]["decomposition"], 4)
        initial = read_json(self.work / "run/graph_initial.json")
        self.assertEqual(initial["cumulative_totals"]["calls"], 0)
        self.assertEqual(initial["logical_cumulative_totals"]["calls"], 2)
        cfg = copy.deepcopy(self.cfg)
        cfg["limits"]["max_logical_calls_per_claim"] = 2
        blocked = self.run_mock("cap", cfg, saved)
        self.assertEqual(blocked["status"], "budget_exhausted")
        self.assertEqual(blocked["totals"]["calls"], 0)
        self.assertEqual(blocked["atomic_attempts"], 0)

    def test_T10_search_only_generation_is_unmeasured(self):
        self.cfg["model"]["generation"] = "SET_MODEL_ID"
        api_settings(self.cfg, True)
        result = self.run_mock()
        self.assertEqual(result["status"], "search_complete")
        self.assertEqual(result["generation_status"], "not_run")
        self.assertEqual(result["generation_attempts"], 0)
        self.assertNotIn("generation", result["totals"]["calls_by_stage"])
        for key in ("generation_format_success", "generation_abstained", "generation_failed", "challenges_format_successful"):
            self.assertIsNone(result[key])
        self.assertEqual(read_jsonl(self.work / "run/challenges.jsonl"), [])
        self.assertTrue(read_json(self.work / "run/action_outcomes_summary.json")["reward_complete"])

    def test_T11_full_generation_remains_supported(self):
        self.cfg["generation"]["enabled"] = True
        result = self.run_mock()
        self.assertEqual(result["status"], "success")
        self.assertGreater(result["totals"]["calls_by_stage"]["generation"], 0)
        self.assertTrue((self.work / "run/action_outcomes.jsonl").exists())

    def attribution_fixture(self):
        candidates = [{"id": "C%d" % i, "discovered_at_step": step}
                      for i, step in enumerate((0, 1, 1, 2, 2, 2), 1)]
        evaluations = [{"candidate_id": c["id"], "potentially_checkable": True} for c in candidates]
        families = [{"id": "F1", "members": ["C1", "C2"]},
                    {"id": "F2", "members": ["C3", "C4"]},
                    {"id": "F3", "members": ["C5", "C6"]}]
        return candidates, evaluations, families

    def test_T12_family_first_discovery_and_repeats(self):
        args = attribute_families(*self.attribution_fixture(), family_complete=True)
        metrics = [step_family_metrics(t, *args, family_complete=True, evaluation_complete=True) for t in range(4)]
        self.assertEqual([m["marginal_family_gain"] for m in metrics], [1, 1, 1, 0])
        self.assertEqual([m["cumulative_family_count"] for m in metrics], [1, 2, 3, 3])
        self.assertEqual(metrics[2]["repeated_family_ids_observed"], ["F2"])

    def test_T13_incomplete_observation_is_not_zero_reward(self):
        self.check_export_failure_and_local_data_integrity()
        self.check_local_csv_and_empty_samples()
        candidates, evaluations, families = self.attribution_fixture()
        evaluations = [e for e in evaluations if e["candidate_id"] != "C5"]
        families[-1]["members"] = ["C6"]
        args = attribute_families(candidates, evaluations, families, family_complete=False)
        metrics = step_family_metrics(2, *args, family_complete=False, evaluation_complete=False)
        self.assertEqual(metrics["unevaluated_candidate_ids"], ["C5"])
        self.assertIsNone(metrics["marginal_family_gain"])
        self.assertEqual(metrics["marginal_family_gain_observed"], 1)
        with self.assertRaises(ValueError):
            attribute_families(candidates, evaluations + evaluations[:1], families, family_complete=False)

    def test_T14_step_cost_call_and_graph_associations(self):
        result = self.run_mock()
        rows = read_jsonl(self.work / "run/action_outcomes.jsonl")
        self.assertEqual(len(rows), result["atomic_attempts"] + 1)
        self.assertEqual(sum(row["cost"]["llm_calls"] for row in rows),
                         read_json(self.work / "run/graph_final.json")["logical_cumulative_totals"]["calls"])
        for row in rows[1:]:
            self.assertTrue(row["source_path"])
            self.assertEqual(row["source_graph_depth"], len(row["source_path"]) - 1)
            self.assertEqual(row["cost"]["llm_calls"], 1 + len(row["decomposition_call_ids"]))
            self.assertTrue((self.work / "run/calls" / (row["expansion_call_id"] + ".json")).exists())
        self.assertFalse(result.get("action_outcomes_error"))

    def test_T15_prefix_and_analysis_are_read_only(self):
        self.run_mock()
        run = self.work / "run"
        before = {p: p.read_bytes() for p in run.rglob('*') if p.is_file()}
        with patch.object(LLMClient, "call", side_effect=AssertionError("Offline analysis must not call a model")):
            summary = analyze_search([run], self.work / "analysis")
            replay = replay_prefix(run, 1, self.cfg, self.work / "prefix")
        self.assertEqual(summary["analyzed_attempts"], 1)
        self.assertEqual(summary["fatal_errors"], 0)
        self.assertEqual(replay["status"], "reconstructed")
        self.assertEqual(read_json(self.work / "prefix/state.json"), reconstruct(run, 1))
        self.assertTrue(all(p.read_bytes() == raw for p, raw in before.items()))
        with self.assertRaises(ValueError):
            reconstruct(run, 4)
        expansion_count = 0
        def interrupt_fixture(stage, user, cid):
            nonlocal expansion_count
            if stage == "expansion":
                expansion_count += 1
                if expansion_count == 2:
                    raise KeyboardInterrupt
            return mock_response(stage,user,cid)
        with patch("cfqg.mock.mock_response",side_effect=interrupt_fixture), self.assertRaises(KeyboardInterrupt):
            self.run_mock("interrupted")
        interrupted_rows = read_jsonl(self.work/"interrupted/action_outcomes.jsonl")
        self.assertEqual(len(interrupted_rows),2)
        self.assertTrue(all(row["marginal_family_gain"] is None for row in interrupted_rows))
        interrupted_analysis = analyze_search([self.work/"interrupted"],self.work/"interrupted_analysis")
        self.assertEqual(interrupted_analysis["analyzed_attempts"],1)
        self.assertEqual(interrupted_analysis["statuses"]["interrupted"],1)
        self.assertEqual(interrupted_analysis["paired_claim_count"],0)
        corrupt = self.work / "corrupt"
        shutil.copytree(run, corrupt)
        with (corrupt/"events.jsonl").open("a",encoding="utf-8") as stream:
            stream.write("{")
        damaged = analyze_search([corrupt], self.work/"damaged_analysis")
        self.assertEqual(damaged["fatal_errors"], 1)
        self.assertTrue(read_jsonl(self.work/"damaged_analysis/analysis_errors.jsonl"))
        replay_prefix(run, 1, self.cfg, self.work / "prefix_post", run_postprocess=True, mock=True)
        recovered = read_json(self.work / "prefix_post/run_manifest.json")
        self.assertEqual(recovered["historical_search_totals"]["calls"], reconstruct(run, 1)["cumulative_totals"]["calls"])

    def test_T16_usage_missing_fields_and_unknown_cost(self):
        from io_retry_checks import check_io_retries
        check_io_retries(self)
        self.cfg["pricing"].update(input_per_million=1, output_per_million=2)
        trace = TraceRecorder(self.work / "cost", self.record, self.cfg, 42, self.registry, self.prompts, True)
        for usage in ({"prompt_tokens": 10, "completion_tokens": 5}, {"input_tokens": 7}):
            record = trace.begin_call("expansion", "unit", {}, "system", "user")
            trace.finish_call(record, {}, "", usage, 0.1)
        self.assertEqual(trace.totals["input_tokens"], 17)
        self.assertEqual(trace.totals["output_tokens"], 5)
        self.assertEqual(trace.totals["usage_missing_calls"], 1)
        self.assertIsNone(trace.totals["estimated_cost"])
        self.assertIsNone(trace.totals["complete_total_tokens"])
        self.assertFalse(usage_numbers({"prompt_tokens": True, "completion_tokens": 2})["complete"])
        self.assertFalse(usage_numbers({"prompt_tokens": "3", "completion_tokens": 2})["complete"])
        self.assertEqual(add_totals({}, {"estimated_cost": 3})["estimated_cost"], 3)
        self.assertIsNone(add_totals({"estimated_cost": None}, {"estimated_cost": 3})["estimated_cost"])

    def test_T17_safety_cap_preserves_real_actions_and_partial_outputs(self):
        def pool(registry, graph, counts, depth, attempts=1):
            action = (graph.initial_roots[0], "Causes")
            return [] if counts.get(action) else [action]
        def accepted_fixture(stage, user, cid):
            if stage == "expansion":
                return "[EXPANSION]\ntext: A gave B feedback.\nkind: situation\nx: A\no: B\nparticipant_roles: A=provider; B=recipient\n[/EXPANSION]"
            return mock_response(stage, user, cid)
        for cap, expected_calls, expected_steps, stage in ((1, 1, 0, "decomposition"), (2, 2, 0, "expansion"),
                                                           (3, 3, 1, "decomposition"), (4, 4, 1, "feasibility"),
                                                           (5, 5, 1, "family")):
            with self.subTest(cap=cap):
                cfg = copy.deepcopy(self.cfg)
                cfg["limits"]["max_logical_calls_per_claim"] = cap
                with patch.object(Registry, "legal_actions", pool), patch("cfqg.mock.mock_response", side_effect=accepted_fixture):
                    result = self.run_mock("cap%d" % cap, cfg)
                self.assertEqual(result["status"], "budget_exhausted")
                self.assertEqual(result["totals"]["calls"], expected_calls)
                self.assertEqual(result.get("atomic_attempts", 0), expected_steps)
                self.assertEqual(result["budget_exhausted_stage"], stage)
                if cap == 3:
                    state = read_json(self.work / "cap3/graph_final.json")
                    self.assertEqual(state["action_history"][0]["outcome"], "accepted")
                    self.assertTrue(state["action_history"][0]["outcome_incomplete"])
                if cap == 5:
                    self.assertTrue(read_jsonl(self.work / "cap5/feasibility.jsonl"))
                    self.assertTrue(all(row["marginal_family_gain"] is None for row in read_jsonl(self.work / "cap5/action_outcomes.jsonl")))

    def test_T18_search_only_cli_resume_and_input_hash(self):
        from batch_failure_checks import check_batch_failures
        check_batch_failures(self, ROOT)
        self.check_shared_retry_and_normal_skip()
        self.check_baseline_analysis_upgrade()
        cfg = copy.deepcopy(self.cfg)
        for key in ("registry_path", "prompts_path", "assets_manifest_path"):
            cfg[key] = str(ROOT / cfg[key])
        cfg["dataset"]["input_path"] = str(self.work / "input.jsonl")
        write_jsonl(self.work / "input.jsonl", [self.record])
        cfg_path = self.work / "config.json"
        write_json(cfg_path, {k: v for k, v in cfg.items() if not k.startswith('_')})
        args = ["--config", str(cfg_path), "--mock", "--all", "--output", str(self.work / "batch")]
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(run_cli(args), 0)
            batch = read_json(self.work / "batch/batch_manifest.json")
            calls = list((self.work / "batch").glob("claims/**/calls/*.json"))
            self.assertEqual(run_cli(args + ["--resume", "--retry-failed"]), 0)
            self.assertEqual(len(calls), len(list((self.work / "batch").glob("claims/**/calls/*.json"))))
            write_jsonl(self.work / "input.jsonl", [{**self.record, "claim": "Different input."}])
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(run_cli(args + ["--resume"]), 2)
        summary = read_json(self.work / "batch/summary.json")
        self.assertIsNone(summary["generation_format_success"])
        self.assertEqual(summary["generation_not_run_claims"], 1)
        self.assertEqual(batch["entries"][0]["manifest"]["status"], "search_complete")

    def test_T19_freeze_first_remainder_and_reject_protocol_changes(self):
        sources = {}
        for name in ("rocstories", "share", "msc", "teleantifraud"):
            sources[name] = str(self.work / (name + ".jsonl"))
            write_jsonl(sources[name], [{"claim_id": name + "0", "claim": "I helped you."}])
        spec = self.work / "sources.json"
        write_json(spec, {"construction_contract": "v3.1-test", "sources": sources})
        first = freeze_claim_splits(spec, self.work / "splits", 1, 3)
        self.assertEqual(first["status"], "awaiting_remaining_claims")
        frozen = (self.work / "splits/claims_4.jsonl").read_bytes()
        for name, path in sources.items():
            write_jsonl(path, [{"claim_id": name + str(i), "claim": "I helped you."} for i in range(3)])
        final = freeze_claim_splits(spec, self.work / "splits", 1, 3, True)
        self.assertEqual(final["status"], "complete")
        self.assertEqual(len(final["remaining_claim_ids"]), 8)
        self.assertFalse(set(final["first_claim_ids"]) & set(final["remaining_claim_ids"]))
        self.assertEqual((self.work / "splits/claims_4.jsonl").read_bytes(), frozen)
        write_json(spec, {"construction_contract": "changed", "sources": sources})
        with self.assertRaises(ValueError):
            freeze_claim_splits(spec, self.work / "splits", 1, 3, True)

    def test_T20_three_variant_source_and_asset_consistency(self):
        parent = ROOT.parent
        for directory in ("src/cfqg", "scripts", "revision_tests", "prompts"):
            for path in (ROOT / directory).glob("*.py" if directory != "prompts" else "*.txt"):
                relative = path.relative_to(ROOT)
                for variant in ("RANDOM", "BFS", "DFS"):
                    self.assertEqual(path.read_bytes(), (parent / variant / relative).read_bytes(), str(relative))
        for variant in ("RANDOM", "BFS", "DFS"):
            self.assertEqual((ROOT / "config/atomic_registry.json").read_bytes(),
                             (parent / variant / "config/atomic_registry.json").read_bytes())
            cfg = load_config(parent / variant / "config.search.example.json")
            self.assertEqual(cfg["search"]["max_expansion_calls"], 30)
            self.assertEqual(cfg["search"]["max_atomic_depth"], 3)
            self.assertEqual(cfg["decomposition"]["max_calls_per_claim"], 31)
