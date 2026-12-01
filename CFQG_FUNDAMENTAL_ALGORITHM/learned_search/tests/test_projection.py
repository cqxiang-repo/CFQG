from copy import deepcopy
from contextlib import redirect_stdout
from dataclasses import replace
from io import StringIO
import json
import logging
from unittest.mock import patch

from cfqg.admission import hard_admission
from cfqg.graph_store import GraphStore
from cfqg.schema import Node
from cfqg.utils import read_json

from ..audit import AuditedTrace
from ..config import Settings
from ..contracts import PROJECTION_VERSION, TechnicalError
from ..data import validate_sample
from ..mock import MockLLM, parser
from ..projection import project_trace
from ..replay import replay_batch, replay_trace
from ..replay_progress import hide_unused_top_p_notice
from ..runtime import SemanticSession, make_decomposer
from .test_semantics import OfflineCase


def make_trajectory(settings, path, with_old_branches):
    graph = GraphStore()
    graph.nodes["N1"] = Node("N1", "A visited the campsite.", "situation", predicate="visit")
    graph.initial_roots = ["N1"]
    if with_old_branches:
        graph.nodes["N2"] = Node("N2", "campsite", "entity")
        graph.add_edge("N1", "N2", "entity_reference", "entity_reference", 0)
    claim = {"claim_id": "MOCK-PROJECTION", "original_claim": graph.nodes["N1"].text,
             "predicted_objective": "veracity", "search_policy": "bfs",
             "budget": {"max_atomic_depth": 3, "max_attempts_per_action": 1}}
    traj = AuditedTrace("mock_projection", path, claim, "synthetic",
                        {"step": 0, "graph": graph.snapshot()})
    events = []
    if with_old_branches:
        events.extend([(("N2", "CapableOf"), "N3", "Old reference supports visits.", "situation"),
                       (("N3", "Causes"), "N4", "Old descendant produces clutter.", "situation")])
    events.extend([(("N1", "HasSubEvent"), "N5", "an admitted campground", "entity"),
                   (("N5", "CapableOf"), "N7", "The campground provides shelter.", "situation"),
                   (("N1", "Causes"), None, None, None)])
    counts = {}
    for step, (action, cid, text, kind) in enumerate(events, 1):
        old = graph.snapshot()
        pool = settings.registry.legal_actions(graph, counts, 3, 1)
        counts[action] = counts.get(action, 0) + 1
        selection = {"step": step, "pre_state_step": step-1, "selected_action": list(action),
                     "pre_step_action_pool": pool, "source_path": graph.path(action[0]),
                     "source_atomic_depth": graph.nodes[action[0]].atomic_depth,
                     "attempt_index": counts[action]}
        parsed = {"text": text, "kind": kind} if cid else {"no_expansion": True, "reason": "fixture"}
        if kind == "situation":
            parsed["roles"] = {"x": "none", "others": [], "semantic_roles": {}}
        decision = hard_admission(action, parsed, graph, settings.registry, 3)
        if cid:
            if not decision["accepted"]:
                raise AssertionError(decision)
            graph.nodes[cid] = Node(cid, text, kind, atomic_depth=graph.nodes[action[0]].atomic_depth+1,
                                    created_at_step=step)
            graph.add_edge(action[0], cid, action[1], "atomic", step)
            if cid == "N7" and with_old_branches:
                graph.nodes["N8"] = Node("N8", "shelter", "entity", created_at_step=step,
                                        atomic_depth=graph.nodes[cid].atomic_depth)
                graph.add_edge(cid, "N8", "entity_reference", "entity_reference", step)
        snapshot = graph.snapshot()
        event = {"step": step, "selected_action": list(action), "parsed_expansion": parsed,
                 "admission_result": decision, "outcome": "accepted" if cid else "no_tail",
                 "node_delta": snapshot["nodes"][len(old["nodes"]):],
                 "edge_delta": snapshot["edges"][len(old["edges"]):]}
        traj.steps.append({"step": step, "action": action, "before": {"step": step-1, "graph": old},
                           "after": {"step": step, "graph": snapshot}, "event": event,
                           "selection": selection, "outcome": event["outcome"]})
    return traj


class TestProjectedReplay(OfflineCase):
    def test_replay_mutes_only_the_known_top_p_notice(self):
        logger = logging.getLogger("transformers.generation.configuration_utils")
        notice = "The following generation flags are not valid and may be ignored: ['top_p']."
        with self.assertLogs(logger, level="WARNING") as logs, hide_unused_top_p_notice():
            logger.warning(notice)
            logger.warning("other configuration warning")
        self.assertEqual([record.getMessage() for record in logs.records], ["other configuration warning"])

    def settings(self):
        settings = Settings()
        # Exercise a legally admitted entity with a test-only relation variant. The
        # current real relation restricts this root to a propositional ATOMIC tail.
        settings.registry.by_name["HasSubEvent"] = {
            **settings.registry.by_name["HasSubEvent"], "allowed_target_kinds": ["situation", "entity"]}
        return settings

    def test_old_branches_never_contribute_to_fgd_ifm_or_labels(self):
        settings = self.settings()
        dirty = make_trajectory(settings, self.output, True)
        clean = make_trajectory(settings, self.output, False)
        original = deepcopy(dirty.steps)
        projection = project_trace(dirty, settings.registry, settings.data["search"])
        stats = projection.statistics
        self.assertEqual(stats["version"], PROJECTION_VERSION)
        self.assertEqual((stats["nodes_before"], stats["nodes_after"]), (7, 3))
        self.assertEqual((stats["actions_before"], stats["actions_after"]), (5, 3))
        self.assertEqual(stats["removed_nodes_by_reason"], {"legacy_entity_reference": 2,
                                                           "legacy_entity_descendant": 2})
        self.assertEqual(stats["filtered_actions_by_reason"], {"legacy_entity_reference": 1,
                                                                "legacy_entity_descendant": 1})
        self.assertEqual(stats["relations_before"]["Causes"], 2)
        self.assertEqual(stats["relations_after"]["Causes"], 1)

        fgd = make_decomposer(settings, True)
        seen = []
        fgd.parser = lambda text: seen.append(text) or parser(text)
        projected, _ = replay_trace(dirty, self.output / "projected", settings, fgd, True,
                                    projection=projection)
        self.assertEqual(seen, ["A visited the campsite.", "an admitted campground",
                                "The campground provides shelter."])
        self.assertEqual(dirty.steps, original)
        control, _ = replay_trace(clean, self.output / "clean", settings, make_decomposer(settings, True), True)
        self.assertEqual([r["historical_step"] for r in projected], [3, 4, 5])
        self.assertEqual([r["projected_step"] for r in projected], [1, 2, 3])
        self.assertEqual([r["labels"]["new_family"] for r in projected], [0, 1, 0])
        self.assertTrue(all(validate_sample(r) for r in projected))
        for actual, expected in zip(projected, control, strict=True):
            for key in ("families_before", "observed_family_ids", "labels", "legal_action_pool"):
                self.assertEqual(actual[key], expected[key])
            self.assertEqual([f["id"] for f in actual["families_after"]],
                             [f["id"] for f in expected["families_after"]])
            for left, right in zip(actual["families_after"], expected["families_after"], strict=True):
                self.assertEqual([{k:v for k,v in m.items() if k not in {"step","source_action_id"}}
                                   for m in left["members"]],
                                 [{k:v for k,v in m.items() if k not in {"step","source_action_id"}}
                                  for m in right["members"]])
        graph = read_json(self.output / "projected" / "graph.json")
        self.assertEqual({n["id"]: n["kind"] for n in graph["nodes"]},
                         {"N1": "situation", "N5": "entity", "N7": "situation"})
        self.assertTrue(all(edge["edge_type"] == "atomic" for edge in graph["edges"]))

    def test_unknown_fallback_masks_current_outcome_and_stops_replay(self):
        settings = self.settings()
        traj = make_trajectory(settings, self.output, True)
        fgd = make_decomposer(settings, True)
        fgd.parser = lambda text: [] if "admitted campground" in text else parser(text)
        original = MockLLM.call

        def invalid_fallback(client, stage, system, user):
            result = original(client, stage, system, user)
            if stage == "decomposition":
                return replace(result, text=json.dumps({"frame": "Camping", "trigger": None,
                    "elements": [{"name": "Place", "type": "unexpected", "definition": "fixture", "value": None}]}))
            return result

        with patch.object(MockLLM, "call", invalid_fallback):
            rows, manifest = replay_trace(traj, self.output / "unknown", settings, fgd, True)
        self.assertEqual(manifest["status"], "failed")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["historical_step"], 3)
        self.assertEqual(rows[0]["status"], "technical_unknown")
        self.assertIsNone(rows[0]["labels"]["new_family"])
        self.assertFalse(validate_sample(rows[0]))
        self.assertNotIn("expansion", manifest["totals"]["calls_by_stage"])

    def test_ifm_format_retry_failure_masks_action_and_stops_replay(self):
        settings = self.settings()
        traj = make_trajectory(settings, self.output, True)
        directory = self.output / "ifm_unknown"
        original = MockLLM.call
        attempts = []

        def incomplete_match(client, stage, system, user):
            result = original(client, stage, system, user)
            if stage == "family":
                request = json.loads(user)
                if request["candidates"][0]["source_action_id"] is not None:
                    attempts.append(request)
                    decisions = json.loads(result.text)["decisions"]
                    decisions[-1]["decision"]["match"] = None
                    return replace(result, text=json.dumps({"decisions": decisions}))
            return result

        with patch.object(MockLLM, "call", incomplete_match):
            rows, manifest = replay_trace(traj, directory, settings, make_decomposer(settings, True), True)
        self.assertEqual(len(attempts), 2)
        self.assertEqual(attempts[0]["families"], attempts[1]["families"])
        self.assertIn("field match", attempts[1]["format_correction"])
        self.assertEqual(manifest["status"], "failed")
        self.assertEqual([row["historical_step"] for row in rows], [3])
        row = rows[0]
        self.assertEqual(row["status"], "technical_unknown")
        self.assertIsNone(row["labels"]["new_family"])
        self.assertIsNone(row["observed_family_ids"])
        self.assertFalse(validate_sample(row))
        self.assertEqual(row["families_after"], read_json(directory / "initial_state.json")["families"])
        self.assertEqual(manifest["totals"]["parser_results_by_stage"]["family"],
                         {"attempted": 3, "accepted": 1, "rejected": 2})

    def test_replay_progress_and_interrupt_keep_valid_label_counts(self):
        settings = self.settings()
        trajectory = make_trajectory(settings, self.output, True)
        projection = project_trace(trajectory, settings.registry, settings.data["search"])
        output = self.output / "replay"
        output.mkdir()
        original = SemanticSession.observe

        def interrupt(session, claim, objective, graph, new_ids, step, action_id):
            if step == 4:
                raise KeyboardInterrupt
            return original(session, claim, objective, graph, new_ids, step, action_id)

        with patch.object(SemanticSession, "observe", interrupt), redirect_stdout(StringIO()) as console:
            summary = replay_batch([(trajectory, projection)], output, settings, make_decomposer(settings, True),
                                   True, show_progress=True)
        self.assertEqual((summary["status"], summary["valid_rows"], summary["unknown_rows"]), ("interrupted", 1, 1))
        self.assertIn("步骤 1/3（历史第 3 步）", console.getvalue())
        self.assertIn("开始本地 FST 分析", console.getvalue())
        self.assertIn("可训练标签 1 条，未知 1 条", console.getvalue())
        self.assertEqual(read_json(output / "replay_summary.json"), summary)

    def test_retained_action_causality_and_attempt_are_rechecked(self):
        settings = self.settings()
        for field, value in (("attempt_index", 2), ("source_path", [])):
            traj = make_trajectory(settings, self.output, True)
            traj.steps[2]["selection"][field] = value
            with self.assertRaisesRegex(TechnicalError, "source path, depth or attempt index"):
                project_trace(traj, settings.registry, settings.data["search"])
