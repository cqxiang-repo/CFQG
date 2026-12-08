"""Deterministic v0.3 acceptance tests for state, accounting, and complete runs."""
from copy import deepcopy
from random import Random
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import json

from cfqg.llm_client import LLMError
from cfqg.co_explore_v03 import Config, run
from cfqg.co_explore_v03.cli import main
from cfqg.co_explore_v03.engine import Engine
from cfqg.co_explore_v03.fgd import FrameAdapter
from cfqg.co_explore_v03.mock import ScriptedTransport
from cfqg.co_explore_v03.schema import Action, Budget, ReasoningResult, Search
from cfqg.co_explore_v03.search import choose_new_action
from cfqg.co_explore_v03.semantic import load_registry
from cfqg.co_explore_v03.trace import Trace, dumps, replay_trace


CLAIM = "我以前帮你修改过论文。"
ROOT_SPEC = {"node_id": "N0", "operator": "expand", "relation": "HasSubEvent",
             "actor_scope": ["A"], "object_scope": ["paper"]}
EXP = {"candidates": [
    {"text": "A 与 B 讨论论文结构", "kind": "situation",
     "participants": {"x": ["A"], "others": ["B"]}, "object_refs": ["paper"],
     "atomic_roles": {"x": "A", "others": ["B"]}, "relation_subjects": []}
]}
COND = {"text": "A 实际讨论过修改", "kind": "experience", "source_refs": ["N0", "c1"]}


def analysis(claim=CLAIM):
    draft = ScriptedTransport().default("analysis", {"claim": claim})
    draft["root"].update(participants={"x": ["A"], "others": ["B"]}, object_refs=["paper"],
                         atomic_roles={"x": "A", "others": ["B"]})
    draft["entities"].append({"id": "paper", "label": "B 的论文", "kind": "document"})
    draft["unresolved_interpretations"] = ["可能给建议，也可能亲自编辑；方式未披露"]
    return draft


def target(ref="N0", name=None, mode="private_template"):
    draft = ScriptedTransport.target(ref)
    draft["construction_mode"] = mode
    if name:
        draft["proposition_schema"] = name
    return draft


def path(local_id="p1", action=None, ref="N0", conditions=None):
    return {"local_id": local_id, "semantic_refs": [ref], "commitment_refs": ["c1"],
            "claimant_access_if_true": "参与论文本身的修改可能知道结构取舍",
            "claimant_access_without_experience": "成稿的读者可能知道最终结构",
            "missing_kind": "semantic_structure", "construction_hint": "private_template", "added_conditions": [COND] if conditions is None else conditions,
            "missing": f"需要语义范围 {local_id}", "expected_result": "与修改活动有关的候选结构",
            "action": action or ROOT_SPEC}


def result(paths=(), targets=(), decisions=()):
    return {"continuations": list(decisions), "new_paths": list(paths), "direct_targets": list(targets)}


def decision(op, path_id="P1", version=1, refs=(), children=(), targets=(), retry=None):
    return {"path_id": path_id, "path_version": version, "op": op,
            "matched_refs": list(refs), "children": list(children), "targets": list(targets),
            "added_conditions": [], "explanation": "检查本次交付结构", "retry_action": retry,
            "search_support": {"refs": list(refs), "explanation": "实际交付细化了与原预期有关的活动结构"}
            if op in {"bind", "complete"} and refs else None}


def config(**values):
    return Config(search=Search(epsilon=0, max_semantic_ops=2, **values))


def read(directory, name):
    return json.loads((Path(directory) / name).read_text(encoding="utf-8"))


class CoreTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = load_registry()

    def engine(self, cfg=None):
        cfg = cfg or config()
        model = ScriptedTransport({"analysis": [analysis()]})
        engine = Engine(CLAIM, "C001", cfg, Trace(cfg, "C001", None), self.registry, model, None)
        self.assertIsNone(engine.initialize())
        return engine

    def test_analysis_literal_commitments_and_role_scoping(self):
        claims = [
            ("我听说你去露营了", "A 只承诺听说，B 是报道中的参与者"),
            ("我以前帮你修改过论文。", "协助方式未披露"),
        ]
        for original, interpretation in claims:
            draft = analysis(original)
            # These are fixture outputs. Program validation preserves explicit stance and role IDs.
            draft["unresolved_interpretations"] = [interpretation]
            model = ScriptedTransport({"analysis": [draft]})
            cfg = Config(search=Search(max_semantic_ops=0))
            with TemporaryDirectory() as temp:
                output = run(original, cfg, transport=model, output_dir=temp)
                claim = read(output.output_dir, "claim.json")
                self.assertEqual(claim["unresolved_interpretations"], [interpretation])
                self.assertEqual(list(claim["entities"])[:2], ["A", "B"])
            self.assertEqual(model.calls[0], ("analysis", {"claim": original}))
        invalid = analysis()
        invalid["commitments"][0]["source_span"] = "双方亲自完成每项修改"
        failing = run(CLAIM, Config(), output_dir=None, transport=ScriptedTransport({"analysis": [invalid]}))
        self.assertEqual(failing.stop_reason, "analysis_invalid")

    def test_claim_roles_are_reserved_even_if_entity_drafts_omit_them(self):
        draft = analysis()
        draft["entities"] = [entry for entry in draft["entities"] if entry["id"] not in {"A", "B"}]
        cfg = Config(search=Search(max_semantic_ops=0))
        output = run(CLAIM, cfg, output_dir=None, transport=ScriptedTransport({"analysis": [draft]}))
        self.assertEqual(output.status, "ok")
        draft["entities"].append({"id": "B", "label": "invalid", "kind": "object"})
        output = run(CLAIM, cfg, output_dir=None, transport=ScriptedTransport({"analysis": [draft]}))
        self.assertEqual(output.stop_reason, "analysis_invalid")

    def test_registry_rejects_invalid_actions_and_preserves_direction(self):
        engine = self.engine()
        graph = engine.graph
        cases = [
            {"relation": "HasRule"}, {"relation": "isFilledBy"},
            {"relation": "ObjectUse"}, {"node_id": "N99"},
            {"actor_scope": ("X",)}, {"object_scope": ("X",)},
            {"operator": "fgd"},
        ]
        good = graph.validate_action(Action.model_validate_json(dumps(ROOT_SPEC)))
        self.assertEqual(good.actor_scope, ("A",))
        for changes in cases:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                graph.validate_action(good.model_copy(update=changes))
        self.assertIn("头事件在尾事件之后", self.registry.by_name["isAfter"]["atomic_meaning_zh"])
        self.assertEqual(self.registry.by_name["isAfter"]["tail_semantics"], "earlier_event")

    def test_graph_multiedges_min_depth_provenance_and_hypothesis(self):
        engine = self.engine()
        graph = engine.graph
        raw = graph_drafts(EXP)
        for index, relation in enumerate(["isAfter", "HasSubEvent", "isAfter"], 1):
            spec = Action(node_id="N0", operator="expand", relation=relation)
            graph.add_result(SimpleNamespace(spec=spec, id=f"A{index}"), raw, "ok", [])
        self.assertEqual(len(graph.nodes), 2)
        self.assertEqual([edge["relation"] for edge in graph.outgoing("N0")], ["isAfter", "HasSubEvent"])
        self.assertEqual(graph.incoming("N1", "isAfter")[0]["source_action_ids"], ["A1", "A3"])
        self.assertEqual(graph.node("N1")["source_action_ids"], ["A1", "A2", "A3"])
        self.assertEqual(graph.node("N1")["epistemic_status"], "hypothetical")
        self.assertEqual(len(engine.claim["commitments"]), 1)
        altered = deepcopy(EXP)
        altered["candidates"][0]["participants"] = {"x": ["B"], "others": ["A"]}
        altered["candidates"][0]["atomic_roles"] = {"x": "B", "others": ["A"]}
        graph.add_result(SimpleNamespace(spec=spec, id="A4"), graph_drafts(altered), "ok", [])
        self.assertEqual(len(graph.nodes), 3)
        graph.insert_edge("N1", "N2", "HasSubEvent", "A5")
        graph.insert_edge("N2", "N1", "HasSubEvent", "A5")
        self.assertEqual(graph.local_context("N2")["nodes"][-1]["id"], "N2")

    def test_boundary_depth_still_allows_fgd_and_slots_cannot_expand(self):
        engine = self.engine(Config(search=Search(max_depth=0)))
        self.assertEqual([spec.operator for spec in engine.graph.legal_specs("N0")], ["fgd"])
        with self.assertRaises(ValueError):
            engine.graph.validate_action(Action(node_id="S1", operator="fgd"))

    def test_scheduler_epsilon_and_empty_frontiers(self):
        guided = Action(node_id="N0", operator="expand", relation="isBefore")
        opened = Action(node_id="N1", operator="fgd")
        self.assertIsNone(choose_new_action([], [], 0, Random(1)))
        self.assertEqual(choose_new_action([guided], [], 1, Random(1)), (guided, "guided"))
        self.assertEqual(choose_new_action([], [opened], 0, Random(1)), (opened, "open"))
        for eps, expected in [(0, (guided, "guided")), (1, (opened, "open"))]:
            self.assertEqual(choose_new_action([guided], [opened], eps, Random(1)), expected)

    def test_compatible_cache_filters_by_roles_and_objects_and_shares_base_budget(self):
        engine = self.engine()
        spec = Action(node_id="N0", operator="expand", relation="HasSubEvent")
        call = engine.operators.prepare(spec, engine.claim)
        ex = engine.pool.begin(spec, "open", call, [0, 1])
        res = engine.graph.add_result(ex, graph_drafts(EXP), "ok", [])
        engine.pool.commit(ex, res)
        scoped = engine.graph.validate_action(Action.model_validate_json(dumps(ROOT_SPEC)))
        related = engine.operators.prepare(scoped, engine.claim)
        problem = {"lineage_id": "p", "missing": "object"}
        self.assertEqual(engine.pool.reused(scoped, problem, related), ("A1", ("N1", "E1"), "compatible_subset"))
        engine.pool.consumed.add(engine.pool.problem(problem, "A1"))
        self.assertIsNone(engine.pool.reused(scoped, problem, related))
        self.assertIsNone(engine.pool.reused(scoped.model_copy(update={"actor_scope": ("B", "Z")}), problem, related))
        second = engine.pool.begin(scoped, "guided", related, [1, 0])
        self.assertEqual(second.attempt, 2)
        self.assertFalse(engine.pool.can_execute(spec))

    def test_local_fgd_preserves_multiple_frames_and_fe_provenance(self):
        frame = lambda name: SimpleNamespace(name=name, values=(("Agent", "A"),))
        fgd = FrameAdapter(lambda text: [frame("Editing"), frame("Discussion"), frame("Editing")],
                           lambda name: {"Agent": ("Core", "Involved person"), "Other": ("Extra-thematic", "drop")},
                           "fixture")
        slots = fgd({"text": "A edits"}, {"A": {"label": "claimant"}})
        self.assertEqual([(item["frame_id"], item["bound_refs"], item["source"]) for item in slots],
                         [("Editing", ["A"], "framenet"), ("Discussion", ["A"], "framenet")])

    def test_independent_revise_has_audit_parent_and_same_redirect_lineage(self):
        engine = self.engine()
        spec = Action.model_validate_json(dumps(ROOT_SPEC))
        call = engine.operators.prepare(spec, engine.claim)
        ex = engine.pool.begin(spec, "guided", call, [1, 0])
        res = engine.graph.add_result(ex, graph_drafts(EXP), "ok", [])
        engine.pool.commit(ex, res)
        state = engine.state
        root_delivery = engine.pool.new_delivery(refs=["N0"])
        state.apply(ReasoningResult.model_validate_json(dumps(result(paths=[path()]))),
                    root_delivery, {"N0"}, engine.action_opportunity)
        alternate = path("p2", {"node_id": "N1", "operator": "fgd"}, "N1", [])
        alternate.update(independent_basis=True, independent_basis_reason="改为讨论角色",
                         claimant_access_if_true="出席讨论提供口头交流内容")
        delivery = engine.pool.new_delivery("A1", ["N1", "E1"], [("P1", 1)])
        state.apply(ReasoningResult.model_validate_json(dumps(result(decisions=[
            decision("revise", children=[alternate])
        ]))), delivery, {"N0", "N1", "E1"}, engine.action_opportunity)
        child = state.paths["P2"]
        self.assertIsNone(child["parent_id"])
        self.assertEqual((child["lineage_id"], child["revision_origin"], child["redirect_count"]),
                         ("P1", "P1", 1))
        self.assertEqual(child["condition_ids"], [])
        self.assertTrue(state.paths["P1"]["condition_ids"])
        later = engine.pool.new_delivery("A1", ["N1", "E1"], [("P2", 1)])
        state.apply(ReasoningResult.model_validate_json(dumps(result(decisions=[
            decision("revise", "P2", children=[alternate])
        ]))), later, {"N0", "N1", "E1"}, engine.action_opportunity)
        self.assertNotIn("P3", state.paths)

    def test_provider_requires_no_external_tools(self):
        from cfqg.config import load_config
        from cfqg.co_explore_v03.model import ProviderTransport
        config_path = Path(__file__).resolve().parents[1] / "config.example.json"
        legacy = load_config(config_path)
        legacy["api"]["extra_body"]["tools"] = [{"type": "web_search"}]
        cfg = Config(model="test")
        with self.assertRaisesRegex(ValueError, "External tools"):
            ProviderTransport(legacy, cfg, Trace(cfg, "C001", None))


def graph_drafts(payload):
    from cfqg.co_explore_v03.schema import Expansion
    return Expansion.model_validate(payload).candidates


class IntegrationTests(TestCase):
    def test_direct_target_without_search_and_offline_trace_replay(self):
        cfg = Config(search=Search(max_semantic_ops=0))
        with TemporaryDirectory() as temp, patch("urllib.request.OpenerDirector.open",
                                                  side_effect=AssertionError("offline fixture")):
            model = ScriptedTransport({"analysis": [analysis()]})
            output = run(CLAIM, cfg, transport=model, output_dir=temp)
            self.assertEqual((output.status, output.usage["model_calls"]), ("ok", 3))
            self.assertEqual(output.targets[0]["origin"], "direct")
            self.assertEqual(output.challenges[0]["truth_status"], "requires_user_confirmation")
            self.assertIn("确认", output.challenges[0]["usage_conditions"][-1])
            replayed = replay_trace(Path(output.output_dir) / "trace.jsonl")
            for section in ("semantic_graph", "reasoning_paths", "targets"):
                self.assertEqual(replayed[section], read(output.output_dir, section + ".json"))

    def test_full_search_shared_requests_binding_conditions_final_delta_and_replay(self):
        fgd = {"node_id": "N1", "operator": "fgd"}
        model = ScriptedTransport({"analysis": [analysis()], "expansion": [EXP],
            "fgd_fallback": [{"slots": [{"meaning": "修改前后结构", "bound_refs": ["paper"]}]}],
            "reasoning": [
                result(paths=[path("p1"), path("p2")], targets=[target()]),
                result(decisions=[
                    decision("bind", refs=["N1"], children=[path("p3", fgd, "N1", [])]),
                    decision("complete", "P2", refs=["E1"], targets=[target("E1", "修改活动的分工")])]),
                result(decisions=[decision("complete", "P3", refs=["S1"],
                                            targets=[target("S1", "论文主要结构的修改方式")])]),
            ]})
        with TemporaryDirectory() as temp:
            output = run(CLAIM, config(), output_dir=temp, transport=model)
            self.assertEqual(output.usage["semantic_ops"], 2)
            self.assertEqual(output.usage["reasoning_steps"], 3)
            self.assertEqual(output.usage["model_calls"], 7)
            persisted = read(output.output_dir, "reasoning_paths.json")
            self.assertEqual(persisted["open_paths"], [])
            parent, _, child = persisted["paths"]
            self.assertEqual(child["condition_ids"], parent["condition_ids"])
            bound = next(item for item in output.targets if item["source_path_id"] == child["id"])
            self.assertEqual(bound["condition_ids"][:1], parent["condition_ids"])
            actions = read(output.output_dir, "actions.json")
            self.assertEqual(actions["deliveries"][1]["request_keys"], [["P1", 1], ["P2", 1]])
            self.assertEqual(actions["results"][1]["slot_ids"], ["S1"])
            self.assertEqual(replay_trace(Path(output.output_dir) / "trace.jsonl")["reasoning_paths"], persisted)

    def test_dense_local_fgd_delivers_all_slot_ids_before_finalization(self):
        cfg = Config(search=Search(max_depth=0, max_semantic_ops=1))
        slots = [{"frame_id": f"Fixture_{n}", "fe_name": f"Context_{n}", "bound_refs": [],
                  "source": "framenet", "meaning": ("复杂的框架槽位说明" * 66)[:290]} for n in range(16)]
        class LastSlotTransport(ScriptedTransport):
            def default(self, stage, data):
                if stage == "reasoning" and "S16" in data["delivery"]["delivered_refs"]:
                    return result(targets=[target("S16", "末轮的框架目标")])
                return super().default(stage, data)

        outputs = LastSlotTransport({"analysis": [analysis()]})
        run_result = run(CLAIM, cfg, output_dir=None, transport=outputs,
                         local_fgd=lambda node, entities: slots)
        packets = [data for stage, data in outputs.calls if stage == "reasoning"]
        full_meanings = {row["id"]: row["meaning"] for data in packets for row in data["structures"]
                         if row["id"] in data["delivery"]["delivered_refs"] and "meaning" in row}
        self.assertEqual(full_meanings, {f"S{n}": slot["meaning"] for n, slot in enumerate(slots, 1)})
        self.assertEqual(run_result.usage["model_calls"], len(packets) + 2)
        self.assertTrue(any(item["origin"] == "semantic_context" for item in run_result.targets))

    def test_overflow_replay_uses_existing_graph_and_disables_discovery(self):
        cfg = Config(search=Search(epsilon=0, max_semantic_ops=1, max_paths_per_delivery=1))
        model = ScriptedTransport({"analysis": [analysis()], "expansion": [EXP], "reasoning": [
            result(paths=[path("p1"), path("p2")]),
            result(decisions=[decision("complete", refs=["N1"], targets=[target("N1", "具体讨论方式")])]),
            result(paths=[path("ignored")], decisions=[decision("suspend", "P2")]),
        ]})
        with TemporaryDirectory() as temp:
            output = run(CLAIM, cfg, output_dir=temp, transport=model)
            actions = read(output.output_dir, "actions.json")
            self.assertEqual((output.usage["replay_steps"], output.usage["semantic_ops"]), (1, 1))
            self.assertEqual([row["reuse_type"] for row in actions["deliveries"]], ["root", "new", "exact"])
            self.assertFalse(actions["deliveries"][-1]["discover"])
            self.assertEqual(len(read(output.output_dir, "semantic_graph.json")["nodes"]), 2)
            self.assertEqual(len(read(output.output_dir, "reasoning_paths.json")["paths"]), 2)

    def test_invalid_continuation_is_atomic_and_stale_is_rejected(self):
        cfg = Config(search=Search(epsilon=0, max_semantic_ops=1))
        invalid = target("N99", "无效结构")
        model = ScriptedTransport({"analysis": [analysis()], "expansion": [EXP], "reasoning": [
            result(paths=[path()]),
            result(decisions=[
                decision("suspend", "P1", version=2),
                decision("complete", refs=["N1"], targets=[target("N1", "受影响内容"), invalid]),
            ]),
        ]})
        with TemporaryDirectory() as temp:
            output = run(CLAIM, cfg, output_dir=temp, transport=model)
            self.assertEqual(output.targets, [])
            paths = read(output.output_dir, "reasoning_paths.json")
            self.assertEqual(paths["paths"][0]["terminal_reason"], "invalid_or_missing_decision")
            self.assertEqual(len(paths["conditions"]), 1)

    def test_max_children_and_total_new_paths_share_the_same_step_budget(self):
        fgd = {"node_id": "N1", "operator": "fgd"}
        cfg = config()
        model = ScriptedTransport({"analysis": [analysis()], "expansion": [EXP],
            "fgd_fallback": [{"slots": []}],
            "reasoning": [
                result(paths=[path()]),
                result(paths=[path("p4", fgd, "N1", []), path("p5", fgd, "N1", [])], decisions=[
                    decision("bind", refs=["N1"], children=[path("p2", fgd, "N1"), path("p3", fgd, "N1")]),
                ]),
                result(decisions=[decision("suspend", "P2"), decision("suspend", "P3"), decision("suspend", "P4")]),
            ]})
        with TemporaryDirectory() as temp:
            output = run(CLAIM, cfg, output_dir=temp, transport=model)
            self.assertEqual(len(read(output.output_dir, "reasoning_paths.json")["paths"]), 4)

    def test_empty_or_invalid_retry_spends_logical_and_model_budgets(self):
        cfg = config()
        model = ScriptedTransport({"analysis": [analysis()],
            "expansion": ["not JSON", {"candidates": []}, LLMError("transient"), EXP],
            "reasoning": [
                result(paths=[path()]),
                result(decisions=[decision("no_match", retry=ROOT_SPEC)]),
                result(decisions=[decision("complete", version=2, refs=["N1"], targets=[target("N1")])]),
            ]})
        with TemporaryDirectory() as temp:
            output = run(CLAIM, cfg, output_dir=temp, transport=model)
            self.assertEqual(output.status, "ok")
            self.assertEqual((output.usage["semantic_ops"], output.usage["failed_calls"]), (2, 2))
            self.assertEqual(output.usage["model_calls"], 9)
            self.assertEqual(output.usage["estimated_calls"], 1)
            path_result = read(output.output_dir, "reasoning_paths.json")["paths"][0]
            self.assertEqual(path_result["version"], 3)
            self.assertEqual(path_result["expected_result"], path()["expected_result"])

    def test_small_budget_makes_no_calls_and_provider_overrun_halts(self):
        model = ScriptedTransport()
        output = run(CLAIM, Config(budget=Budget(max_model_calls=2)), output_dir=None, transport=model)
        self.assertEqual((output.status, len(model.calls)), ("budget_too_small", 0))

        class Overrun(ScriptedTransport):
            def request(self, call, call_id):
                response, usage = super().request(call, call_id)
                return response, {**usage, "total_tokens": 100000}

        output = run(CLAIM, Config(), output_dir=None, transport=Overrun())
        self.assertTrue(output.usage["budget_overrun"])
        self.assertEqual(output.usage["model_calls"], 1)

    def test_generation_rejects_wrong_truth_status_and_caps_output(self):
        from cfqg.co_explore_v03.schema import Output
        cfg = Config(search=Search(max_semantic_ops=0), output=Output(max_challenges=1))
        valid = {"target_id": "T1", "support_id": "U1", "false_premise": "提交后会自动同步。",
                 "utterance": "本地提交之后，远端就自动更新了。", "usage_conditions": ["普通 Git 工作流"],
                 "expected_response": "A 可能指出需要推送", "model_reference_fact": "提交默认写入本地仓库",
                 "rule_scope": "未配置自动发布钩子的普通 Git 仓库"}
        invalid = dict(valid, target_id="T2", truth_status="requires_user_confirmation")
        model = ScriptedTransport({"analysis": [analysis()], "reasoning": [result(targets=[
            target(name="提交与推送", mode="domain_generated"),
            target(name="分支默认可见性", mode="domain_generated"),
        ])], "generation": [{"challenges": [invalid, valid, valid], "rejected": []}]})
        output = run(CLAIM, cfg, output_dir=None, transport=model)
        self.assertEqual([item["target_id"] for item in output.challenges], ["T1"])
        self.assertEqual(output.challenges[0]["truth_status"], "model_assumed_false")

    def test_fixed_seed_gives_same_software_action_trace(self):
        cfg = Config(search=Search(max_semantic_ops=3))
        with TemporaryDirectory() as temp:
            outputs = [run(CLAIM, cfg, transport=ScriptedTransport(), output_dir=temp) for _ in range(2)]
            actions = [read(output.output_dir, "actions.json") for output in outputs]
            self.assertEqual(actions[0], actions[1])

    def test_comparison_uses_all_methods_and_does_not_forward_metadata(self):
        from contextlib import redirect_stdout
        from io import StringIO
        with TemporaryDirectory() as temp, redirect_stdout(StringIO()):
            prompts = Path(temp) / "claims.jsonl"
            prompts.write_text(dumps({"claim_id": "fixture", "claim": CLAIM, "answer": "private metadata"}), encoding="utf-8")
            self.assertEqual(main(["--claims", str(prompts), "--compare", "--mock", "--output-dir", temp]), 0)
            report = next(Path(temp).glob("comparison_seed_*.json"))
            runs = json.loads(report.read_text(encoding="utf-8"))["runs"]
            self.assertEqual(len(runs), 5)
            for row in runs:
                log = Path(row["output_dir"]) / "llm_calls.jsonl"
                self.assertNotIn("private metadata", log.read_text(encoding="utf-8"))
