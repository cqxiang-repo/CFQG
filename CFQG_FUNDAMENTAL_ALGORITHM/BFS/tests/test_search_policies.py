import copy
import json
from pathlib import Path
import random
import tempfile
import unittest
from unittest.mock import patch

from cfqg.config import load_config, validate, ConfigError
from cfqg.graph_store import GraphStore
from cfqg.mock import mock_response
from cfqg.pipeline import run_claim
from cfqg.policies import ACTION_SAMPLING, make_policy
from cfqg.replay import reconstruct

ROOT = Path(__file__).resolve().parents[1]


class SearchPolicyTests(unittest.TestCase):
    def test_frontier_order_backtracking_multiple_roots_and_retries(self):
        expected = {
            "bfs": [("root", "a"), ("root", "b"), ("second", "a"),
                    ("left", "a"), ("right", "a"), ("grandchild", "a")],
            "dfs": [("root", "a"), ("left", "a"), ("grandchild", "a"),
                    ("root", "b"), ("right", "a"), ("second", "a")],
        }
        actions = {"root": ("a", "b"), "second": ("a",), "left": ("a",),
                   "right": ("a",), "grandchild": ("a",), "terminal": ()}
        children = {("root", "a"): ("left", "terminal"),
                    ("root", "b"): ("right",), ("left", "a"): ("grandchild",)}
        class FirstChoice:
            def choice(self, pool):
                return pool[0]
        for name in ("bfs", "dfs"):
            with self.subTest(policy=name):
                graph = GraphStore()
                for text in ("root", "second"):
                    graph.add_node(text=text, kind="situation")
                graph.initial_roots = list(graph.nodes)
                policy = make_policy(name)
                counts, history, selected = {}, [], []
                while True:
                    pool = sorted((node.id, relation) for node in graph.nodes.values()
                                  for relation in actions[node.text] if not counts.get((node.id, relation)))
                    if not pool:
                        break
                    action = policy.select_action(graph, pool, history, FirstChoice())
                    counts[action] = 1
                    label = (graph.nodes[action[0]].text, action[1])
                    selected.append(label)
                    history.append({"action": action, "outcome": "accepted"})
                    for text in children.get(label, ()):
                        child = graph.add_node(text=text, kind="situation")
                        graph.add_edge(action[0], child.id, action[1], "atomic", len(history))
                self.assertEqual(selected, expected[name])
                with self.assertRaises(ValueError):
                    policy.select_action(graph, [], history, FirstChoice())
                # Failure/NONE do not discard a source or its other relations.
                graph = GraphStore()
                node = graph.add_node(text="root", kind="situation")
                policy, counts, selected = make_policy(name), {}, []
                for _ in range(4):
                    pool = [(node.id, r) for r in ("a", "b") if counts.get(r, 0) < 2]
                    action = policy.select_action(graph, pool, [], FirstChoice())
                    counts[action[1]] = counts.get(action[1], 0) + 1
                    selected.append(action[1])
                self.assertEqual(selected, ["a", "a", "b", "b"])
        for name in ("bfs", "dfs"):
            graph = GraphStore()
            graph.add_node(text="root", kind="situation")
            pool = [("N1", "a"), ("N1", "b"), ("N1", "c")]
            chosen = [make_policy(name).select_action(graph, pool, [], random.Random(seed)) for seed in range(12)]
            self.assertGreater(len(set(chosen)), 1)
            self.assertEqual(make_policy(name).select_action(graph,pool,[],random.Random(42)),
                             make_policy(name).select_action(graph,pool,[],random.Random(42)))
        pool = [("N1", "a"), ("N1", "b"), ("N2", "a")]
        actual, reference = random.Random(42), random.Random(42)
        self.assertEqual(make_policy("random").select_action(None, pool, [], actual), reference.choice(pool))
        self.assertEqual(actual.getstate(), reference.getstate())
        with self.assertRaises(ValueError):
            make_policy("unknown")

    def test_pipeline_policies_budget_depth_config_and_manifest(self):
        def fixture(stage, user, call_id):
            if stage == "decomposition":
                return "\n".join("[{}]\nNONE\n[/{}]".format(tag, tag)
                                 for tag in ("FRAMES", "FRAME_ELEMENTS", "OPEN_SLOTS", "ENTITIES"))
            if stage == "expansion":
                return (f"[EXPANSION]\ntext: A helped B with task {call_id}.\nkind: situation\nx: A\no: B\n"
                        "participant_roles: A=helper; B=beneficiary\n[/EXPANSION]")
            return mock_response(stage, user, call_id)
        with tempfile.TemporaryDirectory(prefix="cfqg-search-") as temp:
            for name, sampling in ACTION_SAMPLING.items():
                with self.subTest(policy=name):
                    cfg = copy.deepcopy(load_config(ROOT / "config.example.json"))
                    cfg["search"].update(policy=name, action_sampling=sampling,
                                         max_expansion_calls=7, max_atomic_depth=3,
                                         checkpoints=[0, 3, 6, 7])
                    cfg["feasibility"].update(use_cache=False, cache_path=str(Path(temp) / "cache"))
                    cfg["logging"]["console_progress"] = False
                    validate(cfg)
                    bad = copy.deepcopy(cfg)
                    bad["search"]["action_sampling"] = "wrong"
                    with self.assertRaises(ConfigError):
                        validate(bad)
                    output = Path(temp) / name
                    with patch("cfqg.mock.mock_response", side_effect=fixture):
                        result = run_claim({"claim_id": "SEARCH", "claim": "I helped you revise your paper."},
                                           cfg, output, 42, True)
                    state = reconstruct(output, 7)
                    self.assertEqual(result["search_policy"], name)
                    self.assertEqual(result["atomic_attempts"], 7)
                    self.assertEqual(result["totals"]["calls_by_stage"]["expansion"], 7)
                    self.assertLessEqual(result["totals"]["calls_by_stage"]["decomposition"], 16)
                    self.assertTrue(all(n["atomic_depth"] <= 3 for n in state["graph"]["nodes"]))
                    sources = [h["action"][0] for h in state["action_history"]]
                    if name == "bfs":
                        self.assertEqual(sources, ["N1"] * 7)
                    elif name == "dfs":
                        self.assertIn("N2", sources[1:])
                    if name != "random":
                        initial = json.loads((output / "graph_initial.json").read_text(encoding="utf-8"))
                        self.assertNotEqual(state["rng_state"], initial["rng_state"])
