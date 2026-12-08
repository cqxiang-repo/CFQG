"""Deterministic regressions for the second CFQG v0.3.2 review."""
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase

from cfqg.co_explore_v03 import Config, run
from cfqg.co_explore_v03.mock import ScriptedTransport
from cfqg.co_explore_v03.schema import Action, Budget, Expansion, Search
from test_co_explore_review import FGD, apply, engine, explicit_head
from test_co_explore_v03 import CLAIM, EXP, decision, path, read, result, target


def long_slots(*_):
    return [{"frame_id": "Editing", "fe_name": f"Facet_{n}", "bound_refs": [],
             "source": "framenet", "meaning": f"槽位{n}：" + ("分包交付的语义定义" * 32)[:272]}
            for n in range(1, 13)]


class FragmentTransport(ScriptedTransport):
    def __init__(self, mode):
        super().__init__()
        self.mode = mode

    def default(self, stage, data):
        if stage != "reasoning":
            return super().default(stage, data)
        packet = data["delivery"]
        if not packet["action_id"]:
            return result(paths=[path(action=FGD)] if self.mode != "discovery" else [])
        current = packet["delivered_refs"]
        if "S1" in current:
            if self.mode == "early":
                return result(decisions=[decision("complete", refs=["S1"], targets=[target("S1", "提前完成")])])
            if self.mode == "legacy_negative":
                return result(decisions=[decision("no_match")])
            response = result(decisions=[decision("defer", refs=["S1"])] if data["paths"] else [])
            response["observations"] = [{"refs": ["S1"], "explanation": "初步确认修改范围，尚缺提交依据。"}]
            return response
        carry = data.get("fragment_context", {})
        if "S12" not in current or "S1" not in packet.get("carried_refs", []):
            return result()
        assert any("S1" in note["refs"] for note in carry["observations"])
        combined = target("S1", "由修改范围及提交依据共同形成")
        combined["semantic_refs"] += ["S12"]
        combined["search_support"] = {"refs": ["S1", "S12"], "explanation": "范围和提交依据合起来决定检验目标。"}
        if data["paths"]:
            assert carry["pending_decisions"][0]["matched_refs"] == ["S1"]
            return result(decisions=[decision("complete", refs=["S1", "S12"], targets=[combined])])
        return result(targets=[combined])


def fragment_config(replays=3):
    return Config(search=Search(max_depth=0, max_semantic_ops=1, max_replay_steps=replays),
                  budget=Budget(max_format_retries=0))


class FragmentRegressions(TestCase):
    def test_discovery_combines_earlier_and_later_evidence(self):
        model = FragmentTransport("discovery")
        output = run(CLAIM, fragment_config(), transport=model, local_fgd=long_slots, output_dir=None)
        self.assertEqual(output.status, "ok")
        provenance = output.targets[0]["provenance"][0]
        self.assertEqual(provenance["delivered_refs"], ["S12"])
        self.assertEqual(provenance["carried_refs"], ["S1"])
        self.assertEqual(set(provenance["search_support"]["refs"]), {"S1", "S12"})
        self.assertEqual(output.usage["model_calls"], 4 + output.usage["replay_steps"])

    def test_partial_path_survives_until_a_later_packet_completes_it(self):
        with TemporaryDirectory() as directory:
            output = run(CLAIM, fragment_config(), transport=FragmentTransport("path"),
                         local_fgd=long_slots, output_dir=directory)
            state = read(output.output_dir, "reasoning_paths.json")
            self.assertEqual(state["paths"][0]["progress_refs"], ["S1", "S12"])
            self.assertEqual(state["paths"][0]["terminal_reason"], "target_created")
            records = read(output.output_dir, "actions.json")["delivery_progress"]
            self.assertTrue(any(row["pending_decisions"] for row in records))
            self.assertEqual(len({row["logical_delivery_id"] for row in records}), 1)

    def test_budget_preserves_unfinished_delivery_and_tentative_no_match(self):
        model = FragmentTransport("legacy_negative")
        with TemporaryDirectory() as directory:
            output = run(CLAIM, fragment_config(0), transport=model, local_fgd=long_slots, output_dir=directory)
            self.assertEqual(output.failure_reason, "budget_exhausted")
            progress = read(output.output_dir, "actions.json")["delivery_progress"][-1]
            self.assertEqual(progress["status"], "incomplete")
            self.assertEqual(progress["pending_decisions"][0]["op"], "no_match")
            self.assertIn("S12", progress["undelivered_refs"])
            self.assertEqual(read(output.output_dir, "reasoning_paths.json")["paths"][0]["terminal_reason"],
                             "budget_exhausted")

    def test_invalid_early_fragment_does_not_turn_later_no_match_into_a_conclusion(self):
        class InvalidThenNegative(FragmentTransport):
            def default(self, stage, data):
                if stage == "reasoning" and data["delivery"]["action_id"]:
                    return "malformed" if "S1" in data["delivery"]["delivered_refs"] else result(
                        decisions=[decision("no_match")])
                return super().default(stage, data)

        with TemporaryDirectory() as directory:
            output = run(CLAIM, fragment_config(), transport=InvalidThenNegative("path"),
                         local_fgd=long_slots, output_dir=directory)
            item = read(output.output_dir, "reasoning_paths.json")["paths"][0]
            self.assertEqual(item["terminal_reason"], "reasoning_invalid")
            self.assertEqual(read(output.output_dir, "actions.json")["delivery_progress"][-1]["status"], "incomplete")

    def test_early_complete_still_works_without_remaining_packets(self):
        with TemporaryDirectory() as directory:
            output = run(CLAIM, fragment_config(0), transport=FragmentTransport("early"),
                         local_fgd=long_slots, output_dir=directory)
            self.assertEqual(output.status, "ok")
            self.assertEqual(read(output.output_dir, "reasoning_paths.json")["paths"][0]["terminal_reason"],
                             "target_created")


class SearchRegressions(TestCase):
    def test_scope_and_claimant_access_if_true_are_part_of_cache_problem(self):
        item = engine(draft=explicit_head())
        original = path()
        original["action"] = {"node_id": "N0", "operator": "expand", "relation": "HasSubEvent"}
        one = item.state.plan_child(original_draft(original), {"N0"}, [])
        parent = item.state.prospective_problem(one)
        problems = []
        for patch in ({"actor_scope": ["A"]}, {"object_scope": ["paper"]}, {}):
            proposal = {**original, "action": {**original["action"], **patch}}
            if not patch:
                proposal["claimant_access_if_true"] = "执行提交的人知道提交回执。"
            plan = item.state.plan_child(original_draft(proposal), {"N0"}, [])
            problems.append(item.state.prospective_problem(plan, parent))
        signatures = {item.pool.problem(p, "A1") for p in [parent, *problems]}
        self.assertEqual(len(signatures), 4)
        committed = item.state.commit_child(one)
        self.assertEqual(item.state.paths[committed]["problem_signature"], parent["problem_signature"])
        distinct_basis = {**original, "claimant_access_if_true": "执行提交的人知道提交回执。"}
        self.assertIsNotNone(item.state.plan_child(original_draft(distinct_basis), {"N0"}, []))

    def test_reordered_scope_and_equivalent_basis_do_not_reset_consumption(self):
        item = engine(draft=explicit_head())
        spec = {"node_id": "N0", "operator": "expand", "relation": "HasSubEvent"}
        first = path(action={**spec, "actor_scope": ["A", "B"]})
        second = path(action={**spec, "actor_scope": ["B", "A", "A"]})
        second["claimant_access_if_true"] = " " + first["claimant_access_if_true"] + " "
        plans = [item.state.plan_child(original_draft(draft), {"N0"}, []) for draft in (first, second)]
        version_one = item.state.prospective_problem(plans[0])
        version_two = item.state.prospective_problem(plans[1], version_one)
        self.assertEqual(item.pool.problem(version_one, "A1"), item.pool.problem(version_two, "A1"))

    def test_scope_retry_marks_old_version_as_consumed(self):
        item = engine(draft=explicit_head())
        spec = Action(node_id="N0", operator="expand", relation="HasSubEvent")
        proposal = path(action=spec.model_dump(mode="json"))
        apply(item, result(paths=[proposal]))
        execution = item.pool.begin(spec, "guided", item.operators.prepare(spec, item.claim), [1, 0])
        generated = item.graph.add_result(execution, Expansion.model_validate(EXP).candidates, "ok", [])
        item.pool.commit(execution, generated)
        retry = {**spec.model_dump(mode="json"), "actor_scope": ["A"]}
        old = item.pool.problem(item.state.paths["P1"], execution.id)
        item.ledger.transport = ScriptedTransport({"reasoning": [result(decisions=[decision("no_match", retry=retry)])]})
        item.process_reasoning(item.result_delivery(generated, [("P1", 1)]))
        updated = item.state.paths["P1"]
        self.assertEqual(updated["version"], 2)
        self.assertIn(old, item.pool.consumed)
        self.assertNotIn(item.pool.problem(updated, execution.id), item.pool.consumed)
        self.assertEqual(item.replay().reuse_type, "compatible_subset")

    def test_successful_open_action_cannot_create_unserviceable_path(self):
        cfg = Config(search=Search(allow_guided_actions=False, cache_feedback=False))
        item = engine(draft=explicit_head(), cfg=cfg)
        spec = Action(node_id="N0", operator="expand", relation="HasSubEvent")
        execution = item.pool.begin(spec, "open", item.operators.prepare(spec, item.claim), [0, 1])
        generated = Expansion.model_validate(EXP)
        accepted = item.graph.add_result(execution, generated.candidates, "ok", [])
        self.assertEqual(accepted["status"], "ok")
        item.pool.commit(execution, accepted)
        self.assertNotIn(spec, item.pool.frontiers()[1])
        self.assertFalse(item.action_opportunity(spec, None, execution.id))
        apply(item, result(paths=[path(action=spec.model_dump(mode="json"))]))
        self.assertEqual(item.state.open_paths, set())

    def test_analysis_rejects_role_names_in_entity_id_arrays(self):
        from cfqg.co_explore_v03.model import pack
        from cfqg.co_explore_v03.schema import ClaimDraft
        draft = explicit_head()
        draft["root"]["participants"] = {"A": ["visitor"], "B": ["inviter"]}
        output = run(CLAIM, Config(), transport=ScriptedTransport({"analysis": [draft]}), output_dir=None)
        self.assertEqual(output.stop_reason, "analysis_invalid")
        call = pack(Config(), "analysis", ClaimDraft, {"claim": CLAIM})
        self.assertIn('"participants":{"helper":["A"],"beneficiary":["B"]}', call.system)

    def test_edge_identity_preserves_which_action_selected_each_subject(self):
        draft = explicit_head()
        draft["entities"].append({"id": "C", "label": "编辑 C", "kind": "person"})
        draft["root"]["participants"]["reviewer"] = ["C"]
        draft["root"]["atomic_roles"]["others"].append("C")
        item = engine(draft=draft)
        spec = Action(node_id="N0", operator="expand", relation="oEffect")
        payload = {"text": "B 和 C 都收到了文件", "kind": "situation", "participants": {"recipient": ["B", "C"]},
                   "atomic_roles": {"x": "B", "others": ["C"]}, "object_refs": ["paper"]}
        for count, subject in enumerate(("B", "C", "B"), 1):
            generated = Expansion.model_validate({"candidates": [dict(payload, relation_subjects=[subject])]})
            item.graph.add_result(SimpleNamespace(spec=spec, id=f"A{count}"), generated.candidates, "ok", [])
        edges = {tuple(edge["relation_subjects"]): edge["source_action_ids"] for edge in item.graph.edges.values()}
        self.assertEqual(edges, {("B",): ["A1", "A3"], ("C",): ["A2"]})
        self.assertEqual(len(item.graph.nodes), 2)


def original_draft(payload):
    from cfqg.co_explore_v03.schema import Child
    from cfqg.co_explore_v03.trace import dumps
    return Child.model_validate_json(dumps(payload))
