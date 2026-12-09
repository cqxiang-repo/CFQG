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
