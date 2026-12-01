from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
from random import Random
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from cfqg.action_outcomes import read_jsonl
from cfqg.config import load_config
from cfqg.graph_store import GraphStore
from cfqg.pipeline import run_claim as baseline_run
from cfqg.schema import Edge
from cfqg.shared_initial import prepare_initial_states
from cfqg.utils import read_json, write_jsonl

from .. import BASELINE
from ..audit import inspect_trace
from ..config import Settings
from ..contracts import TechnicalError, canonical_path, labels_for
from ..families import IFM_SYSTEM, FamilyState, JointProvider, update_families
from ..fgd import Decomposer, FrameNetLookup, Instance, adapt_candidates, fallback_result, llm_fallback
from ..mock import lookup
from ..policy import select_action
from ..replay import replay_trace
from ..runtime import make_decomposer


class OfflineCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.output = Path(self.temp.name)
        self.socket = patch("socket.socket.connect", side_effect=AssertionError("Unexpected network access"))
        self.socket.start()
        self.addCleanup(self.socket.stop)


class FakeTrace:
    def __init__(self):
        self.events = []

    def event(self, name, **data):
        self.events.append((name, data))


def make_graph():
    graph = GraphStore()
    root = graph.add_node(text="A sold a bicycle to B.", kind="situation", predicate="sold")
    graph.initial_roots = [root.id]
    return graph, root


class TestFGD(OfflineCase):
    def test_lookup_schema_and_filter(self):
        class Reader:
            def frame_by_name(self, name):
                self.name = name
                return SimpleNamespace(FE={key: SimpleNamespace(coreType=kind, definition=desc)
                    for key, (kind, desc) in lookup("Mock_event").items()})

        reader = Reader()
        schema = FrameNetLookup(reader)
        graph, node = make_graph()
        parsed = [
            Instance("Other", "bicycle", 9, ()),
            Instance("Mock_event", "sold", 2,
                     (("Participant", "A"), ("Participant", "B"), ("MadeUp", "bicycle")))]
        fgd = Decomposer(lambda _: parsed, schema, "fixture")
        log = FakeTrace()
        result = fgd.decompose(node, self.fail, log)
        self.assertEqual(reader.name, "Mock_event")
        self.assertEqual([e.type for e in result.elements], ["Core", "Peripheral"])
        self.assertEqual(result.elements[0].value, ("A", "B"))
        self.assertIsNone(result.elements[1].value)
        self.assertIn("unknown_fe:MadeUp", result.diagnostics)
        self.assertTrue(any("Core-Unexpressed" in s for s in result.diagnostics))
        before = adapt_candidates(graph, node, result, 0, None)
        self.assertEqual(len(before), 2)
        self.assertTrue(before[0].extracted)
        child = graph.add_node(text=node.text, kind="situation", predicate="sold", created_at_step=1)
        graph.add_edge(node.id, child.id, "HasSubEvent", "atomic", 1)
        self.assertIs(fgd.decompose(child, self.fail, log), result)
        later = adapt_candidates(graph, child, result, 1, "A1")
        self.assertEqual(len(later), 3)
        self.assertEqual(later[-1].probe_mode, "EVENT_EXISTENCE")
        self.assertEqual(later[0].source_action_id, "A1")
        self.assertNotEqual(before[0].candidate.id, later[0].candidate.id)
        self.assertEqual(set(graph.nodes), {node.id, child.id})

    def test_fallback_routing_and_validation(self):
        _, node = make_graph()
        log = FakeTrace()
        valid = fallback_result({"frame": "Sale", "trigger": "sold", "elements": [
            {"name": "Seller", "type": "Core", "definition": "Who sells", "value": ["A"]},
            {"name": "Noise", "type": "Extra-thematic", "definition": "Outside frame", "value": None},
        ]}, node.text)
        self.assertEqual(len(valid.elements), 1)
        fixtures = ([], [Instance("A", "x", 0, ()), Instance("B", "y", 0, ())],
                    [Instance("Unknown", "sold", 2, ())])
        for frames in fixtures:
            calls = []
            fgd = Decomposer(lambda text: frames, lookup, "fixture")
            result = fgd.decompose(node, lambda n: calls.append(n.id) or valid, log)
            self.assertEqual(calls, ["N1"])
            self.assertEqual(result.source, "llm_fallback")
        self.assertIsNone(fallback_result({"frame": None, "trigger": None, "elements": []}, node.text).frame)
        with self.assertRaises(TechnicalError):
            fallback_result({"frame": None, "trigger": "sold", "elements": []}, node.text)

    def test_fallback_validates_filtered_fe_and_rejects_unknown_type(self):
        _, node = make_graph()
        entry = {"name": "Seller", "type": "Core-Unexpressed", "definition": "Who sells", "value": None}
        payload = {"frame": "Sale", "trigger": "sold", "elements": [entry]}
        result = fallback_result(payload, node.text)
        self.assertEqual(result.elements, ())
        self.assertEqual(result.diagnostics, ("filtered_fe:Seller:Core-Unexpressed",))
        for kind, value in (("Extra-thematic", [2]), ("UnexpectedFE", None)):
            with self.assertRaises(TechnicalError):
                fallback_result({**payload, "elements": [{**entry, "type": kind, "value": value}]}, node.text)
        payload["elements"] = [{**entry, "type": "UnexpectedFE"}]
        client = SimpleNamespace(call=lambda *a: SimpleNamespace(call_id="MOCK-CALL", text=json.dumps(payload)))
        trace = SimpleNamespace(record_parse=unittest.mock.Mock())
        with self.assertRaisesRegex(TechnicalError, "unknown fallback FE type"):
            llm_fallback(client, trace, node)
        self.assertFalse(trace.record_parse.call_args.args[2])

    def test_path_uses_prefix_and_atomic_depth(self):
        graph, root = make_graph()
        middle = graph.add_node(text="child", kind="situation", created_at_step=1)
        target = graph.add_node(text="bicycle", kind="entity", created_at_step=1)
        graph.edges.extend([Edge(root.id, middle.id, "HasSubEvent", "atomic", 1),
                            Edge(middle.id, target.id, "entity_reference", "entity_reference", 1)])
        old = canonical_path(graph, target.id)
        graph.edges.append(Edge(root.id, target.id, "entity_reference", "entity_reference", 2))
        self.assertEqual(len(old), 3)
        self.assertEqual(len(canonical_path(graph, target.id)), 2)


class TestFamilies(OfflineCase):
    def test_atomic_update_overlap_and_no_future_mutation(self):
        graph, node = make_graph()
        fgd = make_decomposer(Settings(), True)
        result = fgd.decompose(node, self.fail, FakeTrace())
        batch = adapt_candidates(graph, node, result, 0, None)
        state = FamilyState()

        def provider(claim, objective, candidates, before, match="NEW:g"):
            return [{"candidate_id": c.candidate.id, "relevant": "yes", "checkable": "yes",
                     "counterfactual_usable": "yes", "reason": "fixture", "checkable_aspect": c.definition,
                     "condition": "sale test", "subject": "bicycle", "attribute": "identity",
                     "match": match} for c in candidates]

        self.assertEqual(update_families(node.text, "veracity", [], state, self.fail, 0), [])
        observed = update_families(node.text, "veracity", batch, state, provider, 0)
        self.assertEqual(observed, ["F1"])
        self.assertEqual(len(state.members["F1"]), 2)
        before = state.compact()
        snapshot = state.snapshot()
        new_batch = adapt_candidates(graph, node, result, 1, "A1")
        with self.assertRaisesRegex(TechnicalError, "Unknown family match"):
            update_families(node.text, "veracity", new_batch, state,
                            lambda *a: provider(*a, match="F99"), 1)
        self.assertEqual(snapshot, state.snapshot())
        observed = update_families(node.text, "veracity", new_batch, state,
                                   lambda *a: provider(*a, match="F1"), 1)
        self.assertEqual(labels_for(before, observed), {"new_family": 0, "overlap": [1], "valid_mask": True})
        self.assertEqual(before, state.compact())
        self.assertEqual(len(snapshot[0]["members"]), 2)
        self.assertEqual(len(state.snapshot()[0]["members"]), 4)

    def test_joint_prompt_and_response_schema(self):
        graph, node = make_graph()
        fgd = make_decomposer(Settings(), True)
        candidates = adapt_candidates(graph, node, fgd.decompose(node, self.fail, FakeTrace()), 0, None)
        invalid = [{"candidate_id": c.candidate.id, "relevant": "yes", "checkable": "no",
                    "counterfactual_usable": "yes", "reason": "fixture", "checkable_aspect": c.definition,
                    "match": None, "subject": None, "attribute": None, "condition": None} for c in candidates]
        llm = SimpleNamespace(call=unittest.mock.Mock(return_value=SimpleNamespace(
            call_id="MOCK-IFM", text=json.dumps({"decisions": invalid}))))
        joint = JointProvider(llm, 20000)
        self.assertEqual(update_families(node.text, "veracity", candidates, FamilyState(), joint, 0), [])
        llm.call.assert_called_once()
        stage, system, user = llm.call.call_args.args
        self.assertEqual(stage, "family")
        self.assertEqual(system, IFM_SYSTEM)
        self.assertNotIn("Output exactly one block", system)
        self.assertIn("B must independently confirm", system)
        self.assertEqual(set(json.loads(user)), {"claim", "objective", "candidates", "families"})
        for fields in ({"unexpected": "extra"}, {"condition": "unexpected non-null"}):
            decisions = invalid[:1] + [{**invalid[1], **fields}]
            fresh = FamilyState()
            with self.assertRaises(TechnicalError):
                update_families(node.text, "veracity", candidates, fresh, lambda *args: decisions, 0)
            self.assertEqual(fresh.evaluated, {})
            self.assertEqual(fresh.snapshot(), [])

    def test_incomplete_batch_does_not_commit(self):
        graph, node = make_graph()
        fgd = make_decomposer(Settings(), True)
        candidates = adapt_candidates(graph, node, fgd.decompose(node, self.fail, FakeTrace()), 0, None)
        state = FamilyState()
        with self.assertRaisesRegex(TechnicalError, "Missing IFM decision"):
            update_families(node.text, "veracity", candidates, state, lambda *args: [], 0)
        self.assertEqual(state.snapshot(), [])
        self.assertEqual(state.evaluated, {})


class TestHistory(OfflineCase):
    def archive(self):
        settings = Settings()
        cfg = load_config(BASELINE / "config.search.example.json")
        cfg["search"].update(max_expansion_calls=3, checkpoints=[0, 3])
        cfg["logging"]["console_progress"] = False
        claim = {"claim_id": "MOCK-ARCHIVE", "claim": "We went camping together last summer."}
        input_path = self.output / "claim.jsonl"
        write_jsonl(input_path, [claim])
        prepare_initial_states(cfg, input_path, self.output / "shared", mock=True)
        shared = read_json(next((self.output / "shared").glob("claims/*/initial_state.json")))
        path = self.output / "attempt"
        manifest = baseline_run(claim, cfg, path, 42, mock=True, shared_initial=shared)
        return settings, path, manifest, shared

    def test_replay_prefix_and_leakage(self):
        settings, path, manifest, shared = self.archive()
        traj = inspect_trace(path, manifest, shared, settings.registry, "synthetic", "MOCK-ARCHIVE")
        self.assertEqual(len(traj.steps), 3, traj.issues)
        fgd = make_decomposer(settings, True)
        first, _ = replay_trace(traj, self.output / "replay1", settings, fgd, True)
        self.assertEqual([r["step"] for r in first], [1, 2, 3])
        self.assertTrue(all(r["labels"]["valid_mask"] for r in first))
        self.assertNotIn("observed_family_ids", first[0]["action"])
        traj.steps[-1]["event"]["node_delta"] = []
        traj.steps = traj.steps[:2]
        second, _ = replay_trace(traj, self.output / "replay2", settings, fgd, True)
        self.assertEqual(first[:2], second)

    def test_missing_expansion_record_truncates_without_labels(self):
        settings, path, manifest, shared = self.archive()
        events = read_jsonl(path / "events.jsonl")
        failure = next(e for e in events if e["event_type"] == "step_completed" and e["step"] == 2)
        (path / "calls" / (failure["call_id"] + ".json")).unlink()
        traj = inspect_trace(path, manifest, shared, settings.registry, "synthetic", "MOCK-ARCHIVE")
        self.assertEqual(len(traj.steps), 1)
        self.assertTrue(traj.issues[0].startswith("step_2:"))
        rows, _ = replay_trace(traj, self.output / "replay", settings, make_decomposer(settings, True), True)
        self.assertEqual([r["step"] for r in rows], [1])

    def test_corrupt_event_tail_preserves_prefix(self):
        settings, path, manifest, shared = self.archive()
        with (path / "events.jsonl").open("a", encoding="utf-8") as fh:
            fh.write("{")
        traj = inspect_trace(path, manifest, shared, settings.registry, "synthetic", "MOCK-ARCHIVE")
        self.assertEqual(len(traj.steps), 3)
        self.assertTrue(any("Invalid event line" in v for v in traj.issues))


class TestPolicy(OfflineCase):
    def test_near_top_diversity_and_stable_tie(self):
        scores = [{"action": ["N1", f"r{i:02}"], "novelty": 0.2, "direction": [1., 0.]}
                  for i in range(30)]
        scores[-1]["direction"] = [-1., 0.]
        selected, meta = select_action(scores, [[1., 0.]], 1, Random(42), 0.05, 5)
        self.assertEqual(selected, ("N1", "r29"))
        self.assertEqual(meta["mode"], "near_top_diversity")
        selected, _ = select_action(scores[::-1], [], 1, Random(42), 0.05, 5)
        self.assertEqual(selected, ("N1", "r00"))
        first, mode = select_action(scores, [], 5, Random(42), 0.05, 5)
        second, _ = select_action(scores[::-1], [], 5, Random(42), 0.05, 5)
        self.assertEqual(first, second)
        self.assertEqual(mode["mode"], "scheduled_exploration")
