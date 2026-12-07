"""Regressions for the review of 7ca8156d."""
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase

from test_co_explore_v03 import CLAIM, COND, analysis, decision, path, read, result, target
from cfqg.co_explore_v03 import Config, run
from cfqg.co_explore_v03.engine import Engine
from cfqg.co_explore_v03.fgd import FrameAdapter
from cfqg.co_explore_v03.mock import ScriptedTransport
from cfqg.co_explore_v03.model import pack
from cfqg.co_explore_v03.schema import Action, Budget, Expansion, ReasoningResult, Search
from cfqg.co_explore_v03.semantic import load_registry
from cfqg.co_explore_v03.trace import Trace, dumps


FGD = {"node_id": "N0", "operator": "fgd"}


def explicit_head():
    draft = analysis()
    draft["root"].update(participants={"helper": ["A"], "buyer": ["B"]},
                         atomic_roles={"x": "A", "others": ["B"]})
    return draft


def engine(draft=None, cfg=None, fgd=None):
    cfg = cfg or Config()
    model = ScriptedTransport({"analysis": [draft or analysis()]})
    item = Engine(CLAIM, "C001", cfg, Trace(cfg, "C001", None), load_registry(), model, fgd)
    failure = item.initialize()
    if failure:
        raise AssertionError(f"Claim initialization failed: {failure}")
    return item


def apply(item, response, delivery=None, visible=None):
    item.state.apply(ReasoningResult.model_validate_json(dumps(response)),
                     delivery or item.pool.new_delivery(refs=["N0"]),
                     visible or {"N0"}, item.action_opportunity)


class AtomicReview(TestCase):
    def test_open_role_names_do_not_infer_x_and_explicit_mapping_enables_relations(self):
        draft = explicit_head()
        item = engine(draft)
        self.assertEqual(item.graph.registry_roles(item.graph.node("N0")), {"x": "A", "others": ["B"]})
        self.assertIn("xNeed", {spec.relation for spec in item.graph.legal_specs("N0")})
        draft["root"].update(participants={"agent": ["A"], "buyer": ["B"]},
                             atomic_roles={"x": None, "others": []})
        item = engine(draft)
        self.assertNotIn("xNeed", {spec.relation for spec in item.graph.legal_specs("N0")})

    def test_atomic_roles_must_be_distinct_declared_participants(self):
        draft = explicit_head()
        for roles in ({"x": "paper", "others": ["B"]},
                      {"x": "A", "others": ["A"]},
                      {"x": "A", "others": ["B", "B"]}):
            draft["root"]["atomic_roles"] = roles
            response = run(CLAIM, Config(), transport=ScriptedTransport({"analysis": [draft]}), output_dir=None)
            self.assertEqual(response.stop_reason, "analysis_invalid")

    def test_relation_subject_independent_of_tail_focal_participant(self):
        item = engine(explicit_head())
        cases = [
            ("xNeed", "编辑者 B 需要提供文件", {"editor": ["B"]}, "B", ["A"], "ok"),
            ("xEffect", "B 向 A 发送反馈", {"sender": ["B"], "recipient": ["A"]}, "B", ["A"], "ok"),
            ("xEffect", "只有 B 收到反馈", {"recipient": ["B"]}, "B", ["A"], "invalid"),
            ("oEffect", "A 给 B 发送结果", {"sender": ["A"], "recipient": ["B"]}, "A", ["B"], "ok"),
            ("oEffect", "A 给 B 发送文件", {"sender": ["A"], "recipient": ["B"]}, "A", ["A"], "invalid"),
        ]
        for index, (relation, text, participants, focal, subjects, expected) in enumerate(cases):
            with self.subTest(relation=relation, subjects=subjects, text=text):
                spec = item.graph.validate_action(Action(node_id="N0", operator="expand", relation=relation))
                draft = Expansion.model_validate({"candidates": [{
                    "text": text, "kind": "situation", "participants": participants, "object_refs": [],
                    "atomic_roles": {"x": focal, "others": []}, "relation_subjects": subjects,
                }]})
                status = item.graph.add_result(SimpleNamespace(spec=spec, id=f"A{index}"), draft.candidates, "ok", [])
                self.assertEqual(status["status"], expected)
                if expected == "ok":
                    edge = item.graph.lookup(status["edge_ids"][0])
                    self.assertEqual(edge["relation_subjects"], subjects)
                    self.assertEqual(item.graph.node(edge["tail"])["atomic_roles"]["x"], focal)


class ReasoningReview(TestCase):
    def test_full_slot_meanings_split_under_reasoning_budget(self):
        cfg = Config(search=Search(max_depth=0, max_semantic_ops=1, max_replay_steps=3),
                     budget=Budget(reasoning_max_input=4500))
        slots = {str(i): {"frame_id": f"Frame_{i}", "fe_name": f"Element_{i}", "bound_refs": [],
                          "source": "framenet", "meaning": f"第{i}项" + ("独立且完整的语义内容" * 31)[:257]}
                 for i in range(16)}
        model = ScriptedTransport({"analysis": [analysis()]})
        output = run(CLAIM, cfg, output_dir=None, transport=model,
                     local_fgd=lambda *_: list(slots.values()))
        packets = [data for stage, data in model.calls if stage == "reasoning" and data["delivery"]["action_id"]]
        delivered = {row["id"]: row["meaning"] for data in packets for row in data["structures"]
                     if row["id"] in data["delivery"]["delivered_refs"] and "meaning" in row}
        self.assertGreater(len(packets), 1)
        self.assertEqual(set(delivered.values()), {slot["meaning"] for slot in slots.values()})
        self.assertEqual(output.usage["replay_steps"], len(packets) - 1)
        for packet in packets:
            self.assertTrue(set(packet["delivery"]["delivered_refs"]) <= {row["id"] for row in packet["structures"]})

    def test_node_text_and_request_predicates_survive_packets(self):
        cfg = Config(search=Search(epsilon=0, max_semantic_ops=1, max_replay_steps=3),
                     budget=Budget(reasoning_max_input=4300))
        expansion = {"candidates": [
            {"text": f"第{i}项" + ("本轮交付中的完整节点正文" * 25)[:250], "kind": "situation",
             "participants": {"helper": ["A"]}, "object_refs": ["paper"],
             "atomic_roles": {"x": "A", "others": []}, "relation_subjects": []}
            for i in range(3)]}
        proposal = path()
        proposal["missing"] = "原始缺失说明" * 33
        proposal["expected_result"] = "原始预期说明" * 33
        proposal["added_conditions"] = [dict(COND, text="保留实际条件" * 33)]

        class WaitingPath(ScriptedTransport):
            def default(self, stage, data):
                if stage == "reasoning" and not data["delivery"]["action_id"]:
                    return result(paths=[proposal])
                if stage == "reasoning":
                    return result(decisions=[decision("no_match")])
                return super().default(stage, data)

        model = WaitingPath({"analysis": [explicit_head()], "expansion": [expansion]})
        output = run(CLAIM, cfg, output_dir=None, transport=model)
        chunks = [p for stage, p in model.calls if stage == "reasoning" and p["delivery"]["action_id"]]
        self.assertGreater(len(chunks), 1)
        nodes = {row["id"]: row["text"] for data in chunks for row in data["structures"]
                 if row["id"] in data["delivery"]["delivered_refs"] and "text" in row}
        self.assertEqual(set(nodes.values()), {item["text"] for item in expansion["candidates"]})
        for chunk in chunks:
            sent = chunk["paths"][0]
            self.assertEqual(sent["missing"], proposal["missing"])
            self.assertEqual(sent["expected_result"], proposal["expected_result"])
            self.assertEqual(sent["conditions"][0]["text"], proposal["added_conditions"][0]["text"])
        self.assertEqual(output.usage["replay_steps"], len(chunks) - 1)

    def test_citation_and_model_reported_support_are_separate(self):
        item = engine()
        spec = Action(node_id="N0", operator="fgd")
        slot = {"meaning": "修改的范围", "bound_refs": ["paper"], "frame_id": None, "fe_name": None,
                "source": "llm_fallback"}
        execution = item.pool.begin(spec, "open", item.operators.prepare(spec, item.claim), [0, 1])
        semantic = item.graph.add_result(execution, [slot], "ok", [])
        item.pool.commit(execution, semantic)
        packet = item.result_delivery(semantic, [])
        citation, support, wrong = (target("S1", name) for name in ("仅挂接", "具体支持", "无效支持"))
        support["search_support"] = {"refs": ["S1"], "explanation": "将一般修改细化为修改范围"}
        wrong["search_support"] = {"refs": ["N0"], "explanation": "没有引用本轮槽位"}
        apply(item, result(targets=[citation, support, wrong]), packet, {"N0", "S1"})
        first, second = (row["provenance"][0] for row in item.state.targets.values())
        self.assertEqual(first["delivered_refs"], ["S1"])
        self.assertIsNone(first["search_support"])
        self.assertEqual(second["search_support"]["refs"], ["S1"])
        self.assertNotIn("new_discovery", {row["origin"] for row in item.state.targets.values()})

    def test_real_but_unsent_structure_cannot_ground_a_target(self):
        item = engine()
        execution = SimpleNamespace(spec=Action(**FGD), id="A1")
        slot = {"meaning": "已有但未发送的定义", "bound_refs": [], "frame_id": None, "fe_name": None,
                "source": "llm_fallback"}
        item.graph.add_result(execution, [slot], "ok", [])
        self.assertIsNotNone(item.graph.lookup("S1"))
        packet = item.pool.new_delivery(refs=["N0"])
        _, visible = item.reason_input(packet, "reasoning", ReasoningResult)
        self.assertNotIn("S1", visible)
        apply(item, result(targets=[target("S1")]), packet, visible)
        self.assertEqual(item.state.targets, {})

    def test_relation_direction_present_for_reasoning_and_agent(self):
        import json
        from cfqg.co_explore_v03.schema import AgentResult
        item = engine()
        delivery = item.pool.new_delivery(refs=["N0"])
        for stage, schema in (("reasoning", ReasoningResult), ("agent", AgentResult)):
            call, visible = item.reason_input(delivery, stage, schema)
            packet = json.loads(call.user)
            self.assertIn("isAfter", packet["legal_actions"]["N0"])
            self.assertIn("较早", packet["relation_definitions"]["isAfter"])
            self.assertIn("N0", visible)

    def test_failure_statuses_are_distinct(self):
        cfg = Config(search=Search(max_semantic_ops=0), budget=Budget(max_format_retries=0))
        cases = [
            (cfg, {"reasoning": [result()]}, "no_targets"),
            (cfg, {"reasoning": ["malformed"]}, "reasoning_invalid"),
            (cfg, {"reasoning": [result(targets=[target()])], "generation": ["malformed"]}, "generation_invalid"),
            (cfg.model_copy(update={"budget": Budget(reasoning_max_input=1)}), {}, "input_budget"),
            (Config(budget=Budget(max_model_calls=2)), {}, "budget_exhausted"),
        ]
        for cfg, responses, reason in cases:
            with self.subTest(reason=reason):
                output = run(CLAIM, cfg, output_dir=None, transport=ScriptedTransport(responses))
                self.assertEqual(output.failure_reason, reason)


class SearchReview(TestCase):
    def test_fair_open_has_root_discovery_while_legacy_keeps_search_first(self):
        with TemporaryDirectory() as temp:
            for method, expected in (("open_semantic_search", True), ("semantic_search", False)):
                model = ScriptedTransport()
                cfg = Config(method=method, search=Search(max_semantic_ops=0))
                output = run(CLAIM, cfg, output_dir=temp, transport=model)
                self.assertEqual(bool(output.targets), expected)

    def test_strict_open_ablation_keeps_matching_action_in_open_frontier(self):
        cfg = Config(search=Search(allow_guided_actions=False, cache_feedback=False, epsilon=0, max_depth=0))
        item = engine(cfg=cfg)
        apply(item, result(paths=[path(action=FGD)]))
        guided, opened = item.pool.frontiers()
        self.assertEqual(guided, [])
        self.assertEqual([spec.key for spec in opened], [Action(**FGD).key])

    def test_consumption_distinguishes_expected_result_and_conditions(self):
        item = engine()
        spec = Action(**FGD)
        call = item.operators.prepare(spec, item.claim)
        execution = item.pool.begin(spec, "open", call, [0, 1])
        slot = {"meaning": "编辑的结果", "bound_refs": [], "frame_id": None, "fe_name": None,
                "source": "llm_fallback"}
        item.pool.commit(execution, item.graph.add_result(execution, [slot], "ok", []))
        parents = [path("first", FGD), path("second", FGD), path("third", FGD, conditions=[])]
        for draft in parents:
            draft["missing"] = "相同问题"
        parents[1]["expected_result"] = "不同的结果预期"
        apply(item, result(paths=parents))
        one, two, three = (item.state.paths[k] for k in ("P1", "P2", "P3"))
        two["lineage_id"] = three["lineage_id"] = one["lineage_id"]
        item.pool.consumed.add(item.pool.problem(one, execution.id))
        self.assertIsNone(item.pool.reused(spec, one, call))
        self.assertEqual(item.pool.reused(spec, two, call)[2], "exact")
        self.assertEqual(item.pool.reused(spec, three, call)[2], "exact")

    def test_dequeued_cache_rechecks_consumption_and_request_version(self):
        item = engine()
        apply(item, result(paths=[path(action=FGD), path("old", FGD)]))
        spec = Action(**FGD)
        execution = item.pool.begin(spec, "open", item.operators.prepare(spec, item.claim), [0, 1])
        semantic = item.graph.add_result(execution, [], "ok", [])
        item.pool.commit(execution, semantic)
        first, stale = item.state.paths["P1"], item.state.paths["P2"]
        item.pool.consumed.add(item.pool.problem(first, execution.id))
        item.state.close(stale, "suspended", "test_stale")
        item.pool.queue.append(item.pool.new_delivery(execution.id, (), (("P1", 1), ("P2", 1)), "exact", False))
        self.assertIsNone(item.replay())

    def test_no_match_reindexes_new_anchor_and_updates_snapshot_version(self):
        item = engine(explicit_head())
        spec = Action(node_id="N0", operator="expand", relation="HasSubEvent")
        execution = item.pool.begin(spec, "open", item.operators.prepare(spec, item.claim), [0, 1])
        payload = {"candidates": [{"text": "B 提交论文", "kind": "situation",
                    "participants": {"submitter": ["B"]}, "atomic_roles": {"x": "B", "others": []},
                    "object_refs": ["paper"], "relation_subjects": []}]}
        semantic = item.graph.add_result(execution, Expansion.model_validate(payload).candidates, "ok", [])
        item.pool.commit(execution, semantic)
        apply(item, result(paths=[path(action=FGD)]))
        request = item.pool.new_delivery(execution.id, ("N1", "E1"), (("P1", 1),), "new", False)
        apply(item, result(decisions=[decision("no_match", retry={"operator": "fgd", "node_id": "N1"})]),
              request, {"N0", "N1", "E1"})
        self.assertEqual(item.state.export()["node_to_paths"]["N1"], ["P1"])
        self.assertEqual(set(item.pool.requests), {("P1", 2)})
        self.assertEqual(item.state.export()["paths"][0]["version"], 2)

    def test_fgd_prioritizes_core_and_rotates_frames(self):
        frames = lambda _: [SimpleNamespace(name=name, values=()) for name in ("First", "Second")]
        lookup = lambda _: {"A_Peripheral": ("Peripheral", "外围角色"),
                            "B_Core": ("Core", "核心角色一"), "C_Core": ("Core", "核心角色二")}
        fgd = FrameAdapter(frames, lookup, "fixture")
        slots = fgd({"text": "fixture"}, {})
        self.assertEqual([(row["frame_id"], row["fe_name"]) for row in slots[:3]],
                         [("First", "B_Core"), ("Second", "B_Core"), ("First", "C_Core")])

    def test_cache_switch_disables_reuse_but_keeps_current_execution_overflow(self):
        cfg = Config(search=Search(cache_feedback=False))
        item = engine(cfg=cfg)
        apply(item, result(paths=[path(action=FGD)]))
        spec = Action(**FGD)
        call = item.operators.prepare(spec, item.claim)
        execution = item.pool.begin(spec, "open", call, [0, 1])
        slot = {"meaning": "核心定义", "bound_refs": [], "frame_id": "Editing",
                "fe_name": "Action", "source": "framenet"}
        semantic = item.graph.add_result(execution, [slot], "ok", [])
        item.pool.commit(execution, semantic)
        self.assertIsNone(item.pool.reused(spec, item.state.paths["P1"], call))
        for deferred in (False, True):
            item.pool.queue.append(item.pool.new_delivery(execution.id, ("S1",), (("P1", 1),),
                                                          "exact", False, deferred=deferred))
        delivery = item.replay()
        self.assertTrue(delivery.deferred)

    def test_failed_local_fgd_does_not_spend_reserved_reasoning_call_on_fallback(self):
        cfg = Config(search=Search(max_depth=0, max_semantic_ops=1), budget=Budget(max_model_calls=4))
        model = ScriptedTransport()
        with TemporaryDirectory() as temp:
            output = run(CLAIM, cfg, transport=model, output_dir=temp, local_fgd=lambda *_: [])
            actions = read(output.output_dir, "actions.json")
            self.assertEqual(actions["results"][0]["status"], "budget_exhausted")
            self.assertEqual(actions["results"][0]["model_call_ids"], [])
            self.assertEqual(output.usage["model_calls"], 4)
            self.assertTrue(read(output.output_dir, "manifest.json")["fgd"]["local_enabled"])

    def test_local_fgd_runs_when_only_reasoning_and_generation_fit(self):
        cfg = Config(search=Search(max_depth=0, max_semantic_ops=1), budget=Budget(max_model_calls=4))
        slots = [{"meaning": "核心定义", "bound_refs": [], "frame_id": "Editing",
                  "fe_name": "Action", "source": "framenet"}]
        model = ScriptedTransport()
        output = run(CLAIM, cfg, transport=model, output_dir=None, local_fgd=lambda *_: slots)
        self.assertEqual(output.usage["semantic_ops"], 1)
        self.assertNotIn("fgd_fallback", [stage for stage, _ in model.calls])
        self.assertEqual(output.usage["model_calls"], 4)
