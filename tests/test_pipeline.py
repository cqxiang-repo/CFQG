import json
from unittest.mock import patch

from cfqg.mock import mock_response
from cfqg.pipeline import run_claim
from cfqg.replay import reconstruct, replay_prefix
from cfqg.utils import read_json

from _support import Fixture


class PipelineTests(Fixture):
    def run_fixture(self, name="run", seed=42):
        return run_claim(self.claim, self.cfg, self.root / name, seed, mock=True)

    def test_mock_full_pipeline_and_all_real_prefixes(self):
        manifest = self.run_fixture()
        self.assertEqual(manifest["status"], "success")
        self.assertEqual(manifest["successful_challenges"], 3)
        self.assertEqual(manifest["totals"]["calls_by_stage"]["expansion"], 12)
        self.assertLessEqual(manifest["totals"]["calls_by_stage"]["decomposition"], 16)
        previous_nodes = set()
        for step in [0, 3, 6, 9, 12]:
            state = reconstruct(self.root / "run", step)
            self.assertEqual(state, read_json(self.root / "run" / f"checkpoints/step_{step:02d}.json"))
            self.assertEqual(state["expansion_calls"], step)
            self.assertEqual(len({tuple(a) for a in state["attempted_actions"]}), step)
            ids = {n["id"] for n in state["graph"]["nodes"]}
            self.assertTrue(previous_nodes <= ids)
            previous_nodes = ids

    def test_only_claim_is_sent_not_metadata(self):
        self.run_fixture()
        calls = [read_json(p) for p in (self.root / "run/calls").glob("*.json")]
        initialization = next(c for c in calls if c["stage"] == "initialization")
        self.assertEqual(initialization["user_prompt"], self.claim["claim"])
        self.assertFalse(any("THIS_MUST_NOT_REACH_THE_MODEL" in c.get("system_prompt", "") + c.get("user_prompt", "") for c in calls))

    def test_failed_expansions_count_and_are_not_retried(self):
        def fail(stage, user, cid):
            return "malformed" if stage == "expansion" else mock_response(stage, user, cid)
        with patch("cfqg.mock.mock_response", side_effect=fail):
            manifest = self.run_fixture()
        self.assertEqual(manifest["totals"]["calls_by_stage"]["expansion"], 12)
        state = reconstruct(self.root / "run", 12)
        self.assertEqual(len(state["graph"]["nodes"]), 2)  # root + explicit car
        self.assertEqual(len(state["attempted_actions"]), 12)
        self.assertEqual(len(state["graph"]["edges"]), 1)

    def test_transport_failure_uses_budget(self):
        def fail(stage, user, cid):
            if stage == "expansion":
                raise OSError("synthetic connection error")
            return mock_response(stage, user, cid)
        with patch("cfqg.mock.mock_response", side_effect=fail):
            manifest = self.run_fixture()
        self.assertEqual(manifest["totals"]["failed_calls"], 12)
        self.assertEqual(manifest["totals"]["calls_by_stage"]["expansion"], 12)

    def test_early_stop_does_not_fabricate_future_checkpoints(self):
        def stub(stage, user, cid):
            if stage == "initialization":
                return "[NODE 1]\npredicate: be_ready\ntext: A is ready.\nkind: state\nx: none\no: none\n[/NODE]"
            if stage == "expansion":
                return "bad"
            return mock_response(stage, user, cid)
        with patch("cfqg.mock.mock_response", side_effect=stub):
            manifest = self.run_fixture()
        self.assertEqual(manifest["completed_steps"], 1)
        self.assertFalse((self.root / "run/checkpoints/step_03.json").exists())
        with self.assertRaises(ValueError):
            reconstruct(self.root / "run", 3)

    def test_decomposition_budget_includes_initial_nodes(self):
        def stub(stage, user, cid):
            if stage == "initialization":
                return "\n".join(f"[NODE {i}]\npredicate: be_ready\ntext: A is ready for activity {i}.\nkind: state\nx: none\no: none\n[/NODE]" for i in range(1, 21))
            if stage == "expansion":
                return "bad"
            return mock_response(stage, user, cid)
        with patch("cfqg.mock.mock_response", side_effect=stub):
            manifest = self.run_fixture()
        self.assertEqual(manifest["totals"]["calls_by_stage"]["decomposition"], 16)
        state = reconstruct(self.root / "run", 0)
        self.assertEqual(sum(n["decomposition_status"] == "skipped_budget" for n in state["graph"]["nodes"]), 4)

    def test_bad_feasibility_batch_does_not_silently_cluster_subset(self):
        def stub(stage, user, cid):
            return "bad batch" if stage == "feasibility" else mock_response(stage, user, cid)
        with patch("cfqg.mock.mock_response", side_effect=stub):
            manifest = self.run_fixture()
        self.assertEqual(manifest["status"], "failed")
        self.assertNotIn("family", manifest["totals"]["calls_by_stage"])
        self.assertTrue((self.root / "run/feasibility_errors.jsonl").exists())

    def test_no_valid_candidates_does_not_generate(self):
        def stub(stage, user, cid):
            raw = mock_response(stage, user, cid)
            return raw.replace("relevance: yes", "relevance: no") if stage == "feasibility" else raw
        with patch("cfqg.mock.mock_response", side_effect=stub):
            manifest = self.run_fixture()
        self.assertEqual(manifest["status"], "no_feasible_family")
        self.assertNotIn("generation", manifest["totals"]["calls_by_stage"])
        self.assertEqual(read_json(self.root / "run/allocations.json"), [])

    def test_generation_failure_reports_actual_success_count(self):
        count = 0
        def stub(stage, user, cid):
            nonlocal count
            if stage == "generation":
                count += 1
                if count == 2:
                    return "bad"
            return mock_response(stage, user, cid)
        with patch("cfqg.mock.mock_response", side_effect=stub):
            manifest = self.run_fixture()
        self.assertEqual(manifest["status"], "partial")
        self.assertEqual(manifest["successful_challenges"], 2)
        self.assertEqual(manifest["planned_challenges"], 3)

    def test_prefix_postprocessing_uses_cache_and_fresh_global_family(self):
        self.run_fixture()
        result = replay_prefix(self.root / "run", 3, self.cfg, self.root / "prefix3", run_postprocess=True, mock=True)
        self.assertEqual(result["status"], "success")
        manifest = read_json(self.root / "prefix3/run_manifest.json")
        self.assertEqual(manifest["totals"]["calls_by_stage"]["family"], 1)
        self.assertNotIn("feasibility", manifest["totals"]["calls_by_stage"])
        final_families = read_json(self.root / "run/families.json")
        prefix_families = read_json(self.root / "prefix3/families.json")
        self.assertLess(len(prefix_families[0]["members"]), len(final_families[0]["members"]))

    def test_secrets_not_written_to_any_log(self):
        self.run_fixture()
        for path in (self.root / "run").rglob("*"):
            if path.is_file():
                self.assertNotIn(self.cfg["api"]["api_key"], path.read_text(encoding="utf-8"))

    def test_same_seed_preserves_action_sequence(self):
        self.run_fixture("first")
        self.run_fixture("second")
        def actions(name):
            return [json.loads(line)["selected_action"] for line in (self.root / name / "events.jsonl").read_text(encoding="utf-8").splitlines() if json.loads(line)["event_type"] == "action_selected"]
        self.assertEqual(actions("first"), actions("second"))
