"""Deterministic checks for the independent co-exploration mode."""
import json
from types import SimpleNamespace
import unittest

from cfqg.co_explore_v04.coexplore import CoExploreConfig, CoExploreRun
from cfqg.co_explore_v04.fgd import LocalFGD
from test_co_explore_v04_phase1 import Scripted, node


def frame_parser(text):
    return [SimpleNamespace(name="Fixture", trigger=text.split()[0], offset=0, values=(("Actor", "A"),))]


def fixture_fgd():
    schema = {"Actor": ("Core", "An actor"), **{
        f"Peripheral{i}": ("Peripheral", f"Definition {i}") for i in range(16)
    }}
    return LocalFGD(frame_parser, lambda name: schema, version="fixture-only")


def semantic_session(claim, *answers, **kwargs):
    return CoExploreRun(claim, output_dir=None, transport=Scripted(*answers), **kwargs)


class CoExplorationTests(unittest.TestCase):
    def test_claim_adapter_and_full_root_fgd(self):
        claim = "我去年去看了比赛。"
        draft = node("A went to watch a match last year.")
        s = semantic_session(claim, draft, local=fixture_fgd(), context="User-provided: B is the recipient.")
        self.assertTrue(s.initialize())
        self.assertEqual(len(s.graph.nodes), 1)
        self.assertEqual(len(s.graph.slots), 17)
        self.assertEqual(json.loads(s.transport.calls[0].user),
                         {"claim": claim, "provided_context": s.claim_context})
        self.assertEqual(s.get_node_context("N0")["text"], draft["text"])
        observation, = s.get_fgd("N0")["observations"]
        self.assertEqual(observation["elements"][0]["observed_text"], "A")
        self.assertEqual(observation["elements"][-1]["fill_status"], "unfilled")
        self.assertEqual(s.snapshot()["graph"]["nodes"][0]["frame_observation_ids"], [observation["id"]])
        self.assertTrue(s.local.extract(draft["text"], None)["cached"])

    def test_root_state_and_unavailable_fgd_remain_available(self):
        s = semantic_session("我不是你的同事。", node("A was not B's colleague.", "state", others=["B"]))
        self.assertTrue(s.initialize())
        self.assertEqual(s.get_fgd("N0")["status"], "fgd_unavailable")
        self.assertNotIn("HasSubEvent", s.get_eligible_actions("N0"))
        self.assertEqual(set(s.graph.nodes), {"N0"})
        self.assertEqual(len(s.transport.calls), 1)

    def test_expansion_normalizes_redundant_other_and_retains_independent_candidates(self):
        root = node("A bought a used car.")
        answers = [
            dict(node("A negotiated with the seller.", others=["B"]), relation="HasSubEvent"),
            node("A inspected the car."),
            node("A paid 1234 dollars."),
        ]
        s = semantic_session("我买过一辆二手车。", root, {"candidates": answers}, local=fixture_fgd())
        self.assertTrue(s.initialize())
        delta = s.expand("N0", "HasSubEvent", "Explore possible first-hand steps")
        self.assertEqual(delta["action"]["status"], "ok")
        self.assertEqual([n["text"] for n in delta["new_nodes"]],
                         ["A negotiated with the seller.", "A inspected the car."])
        self.assertEqual(s.graph.nodes["N1"].others, ())
        self.assertEqual(delta["rejected_summary"], {"unsupported_value": 1})
        self.assertEqual(len(delta["new_fgd"]), 2)
        self.assertTrue(all(x["status"] == "fgd_ok" for x in delta["new_fgd"]))
        self.assertIn("Explore possible first-hand steps", s.transport.calls[-1].user)
        hit = s.expand("N0", "HasSubEvent", "A different Idea")
        self.assertEqual(hit["action"]["status"], "cached")
        self.assertEqual(hit["new_nodes"], [])
        self.assertEqual(hit["action"]["cached_result"]["refs"], ["N1", "N2", "E1", "E2"])
        self.assertEqual(len(s.transport.calls), 2)

    def test_empty_action_is_completed_and_cached(self):
        s = semantic_session("A donated equipment.", node("A donated equipment."), {"candidates": []})
        self.assertTrue(s.initialize())
        self.assertEqual(s.expand("N0", "HasSubEvent")["action"]["status"], "empty")
        self.assertEqual(s.expand("N0", "HasSubEvent")["action"]["status"], "cached")
        self.assertEqual(len(s.transport.calls), 2)

    def test_multiple_parents_reuse_node_without_repeating_fgd(self):
        sample = node("A used a wrench.")
        s = semantic_session("A fixed a shared cabinet.", node("A fixed a shared cabinet."),
                             {"candidates": [node("A tightened the handle."), node("A adjusted a hinge.")]},
                             {"candidates": [sample]}, {"candidates": [sample]}, local=fixture_fgd(),
                             config=CoExploreConfig(budget={"max_expansions": 3, "max_total_tokens": 16000}))
        self.assertTrue(s.initialize())
        s.expand("N0", "HasSubEvent")
        s.expand("N1", "HasSubEvent")
        delta = s.expand("N2", "HasSubEvent")
        self.assertFalse(delta["new_nodes"])
        self.assertFalse(delta["new_fgd"])
        self.assertEqual(delta["newly_supported_old_nodes_or_edges"], [{"node_id": "N3", "edge_id": "E4"}])
        self.assertEqual(len(s.fgd_events), 4)

    def test_qualified_state_needs_conditions_and_cannot_use_event_only_relation(self):
        root = node("A may have been B's neighbor.", "state", others=["B"])
        proposal = node("A used facilities near B's home.", others=["B"])
        s = semantic_session("我可能是你以前的邻居。", root, {"candidates": [
            proposal, dict(proposal, conditions=["If A actually lived in that neighborhood."]),
        ]})
        self.assertTrue(s.initialize())
        invalid = s.expand("N0", "HasSubEvent")
        self.assertEqual(invalid["action"]["reason"], "head_kind")
        self.assertEqual(len(s.transport.calls), 1)
        delta = s.expand("N0", "Causes")
        self.assertEqual(delta["rejected_summary"], {"condition_required": 1})
        tail, = delta["new_nodes"]
        self.assertEqual(tail["conditions"], ["If A actually lived in that neighborhood."])
        self.assertEqual(tail["epistemic_status"], "hypothetical")
