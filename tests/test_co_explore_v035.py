"""Deterministic v0.3.5 regressions, using paper editing and Git fixtures."""
from copy import deepcopy
from tempfile import TemporaryDirectory
from unittest import TestCase

from cfqg.co_explore_v03 import Config, run
from cfqg.co_explore_v03.mock import ScriptedTransport
from cfqg.co_explore_v03.schema import Budget, Search
from test_co_explore_review import apply, engine
from test_co_explore_v03 import CLAIM, COND, EXP, ROOT_SPEC, analysis, decision, path, read, result, target


class ProtocolTests(TestCase):
    def test_private_truth_and_verifier_only_access_do_not_enter_search(self):
        item = engine()
        bad_path = {**path(), "missing_kind": "world_fact",
                    "missing": "实际修改了哪一页", "expected_result": "拿到实际页码"}
        bad_target = {**target(), "claimant_access_if_true": "B 可以查看修订记录"}
        apply(item, result(paths=[bad_path], targets=[bad_target]))
        self.assertEqual(item.state.paths, {})
        self.assertEqual(item.state.targets, {})

    def test_directly_discovered_test_is_not_scheduled_as_a_path(self):
        item = engine()
        grounded = target()
        duplicate = {**path(), "expected_result": grounded["proposition_schema"]}
        apply(item, result(paths=[duplicate], targets=[grounded]))
        self.assertEqual(len(item.state.targets), 1)
        self.assertFalse(item.state.open_paths)

    def test_delivered_structure_alone_cannot_complete(self):
        weak = decision("complete", refs=["N1"], targets=[target("N1", "具体修改过程")])
        weak.pop("search_support")
        cfg = Config(search=Search(max_semantic_ops=1, epsilon=0))
        model = ScriptedTransport({"analysis": [analysis()], "expansion": [EXP],
                                   "reasoning": [result(paths=[path(action=ROOT_SPEC)]),
                                                 result(decisions=[weak])]})
        with TemporaryDirectory() as directory:
            output = run(CLAIM, cfg, output_dir=directory, transport=model)
            self.assertEqual(output.targets, [])
            state = read(output.output_dir, "reasoning_paths.json")
            self.assertEqual(state["paths"][0]["terminal_reason"], "invalid_or_missing_decision")

    def test_equivalent_proposition_merges_but_generation_inherits_only_selected_support(self):
        proposal = target(name="参与修改的部分")
        distinct = deepcopy(proposal)
        distinct["proposition_schema"] += " "
        distinct["claimant_access_if_true"] = "A 在承担章节分工时接触到自己负责的范围"
        distinct["added_conditions"] = [{**COND, "text": "双方保存了分工记录"}]
        other_scope = {**proposal, "verification_scope": {"actor_ids": ["A"], "object_ids": ["paper"]}}
        model = ScriptedTransport({"analysis": [analysis()], "reasoning": [
            result(targets=[proposal, distinct, other_scope])
        ], "generation": [{
            "challenges": [{"target_id": "T1", "support_id": "U2", "false_premise": "你改过【CF_VALUE】。",
                            "utterance": "谢谢你帮我修改【CF_VALUE】。",
                            "expected_response": "A 可能指出自己未修改这一部分。",
                            "placeholder_description": "由 B 填写确认没有由 A 修改的章节"}],
            "rejected": [{"target_id": "T2", "reason_code": "unconstructible", "reason": "理由" * 500}]
        }]})
        cfg = Config(search=Search(max_semantic_ops=0))
        with TemporaryDirectory() as directory:
            output = run(CLAIM, cfg, transport=model, output_dir=directory)
            stats = read(output.output_dir, "metrics.json")["target_pool"]
            self.assertEqual(stats, {"proposed": 3, "unique": 2, "merged": 1, "rejected_or_capped": 0})
            q = output.challenges[0]
            self.assertEqual(len(output.targets[0]["supports"]), 2)
            self.assertEqual(q["support_id"], "U2")
            self.assertIn("双方保存了分工记录", q["usage_conditions"])
            self.assertNotIn("B 能确认实例适用范围", q["usage_conditions"])
            self.assertIn("【由 B 填写确认没有由 A 修改的章节】", q["utterance"])
            self.assertEqual(len(output.targets[1]["generation_reason"]), 300)
            self.assertEqual(q["response_actor"], "A")


class GenerationTests(TestCase):
    def test_bad_items_do_not_block_good_item_or_cause_format_retry(self):
        private = {"target_id": "T1", "support_id": "U1", "false_premise": "你修改了【CF_VALUE】。",
                   "utterance": "谢谢你修改【CF_VALUE】。", "expected_response": "A 可能纠正章节。",
                   "placeholder_description": "B 填写确认错误的章节"}
        domain = {"target_id": "T2", "support_id": "U1", "false_premise": "我上传了当天的草稿。",
                  "utterance": "我当天的草稿上传成功了。", "expected_response": "A 可能更正。",
                  "model_reference_fact": "我当时上传了自己的真实稿件。", "rule_scope": "普通版本管理情形"}
        drafts = [dict(private, expected_response="B 应该纠正章节。"),
                  dict(private, placeholder_description="填写真实章节"), domain,
                  dict(private, utterance="Thanks for editing 【CF_VALUE】."),
                  {"target_id": "T1"}, private]
        model = ScriptedTransport({"reasoning": [result(targets=[
            target(name="修订范围"), target(name="版本更新流程", mode="domain_generated")])],
            "generation": [{"challenges": drafts, "rejected": [{"target_id": "T2", "reason": ["格式无关的附带字段"]}]}]})
        with TemporaryDirectory() as directory:
            output = run(CLAIM, Config(search=Search(max_semantic_ops=0)), transport=model, output_dir=directory)
            self.assertEqual(output.status, "ok")
            self.assertEqual(output.usage["model_calls"], 3)
            self.assertEqual(len(output.challenges), 1)
            self.assertEqual(output.challenges[0]["truth_status"], "requires_user_confirmation")
            import json
            from pathlib import Path
            trace = [json.loads(line) for line in (Path(output.output_dir)/"trace.jsonl").read_text(encoding="utf-8").splitlines()]
            outcomes = next(e["payload"]["outcomes"] for e in trace if e["event"] == "generation_committed")
            self.assertEqual(outcomes["schema_item_invalid"], 1)
            self.assertEqual(outcomes["program_item_rejected"], 4)
            self.assertEqual(outcomes["ancillary_invalid"], 1)

    def test_duplicate_inside_generation_item_does_not_discard_next_item(self):
        from cfqg.co_explore_v03.trace import dumps
        valid = {"target_id": "T1", "support_id": "U1", "false_premise": "你修改了【CF_VALUE】。",
                 "utterance": "谢谢你修改【CF_VALUE】。", "expected_response": "A 可能纠正章节。",
                 "placeholder_description": "B 填写确认错误的章节"}
        malformed_member = '{"target_id":"T1","target_id":"T2"}'
        raw = '{"challenges":[' + malformed_member + ',' + dumps(valid) + '],"rejected":[]}'
        model = ScriptedTransport({"reasoning": [result(targets=[target()])], "generation": [raw]})
        output = run(CLAIM, Config(search=Search(max_semantic_ops=0)), transport=model, output_dir=None)
        self.assertEqual(output.status, "ok")
        self.assertEqual(output.usage["model_calls"], 3)

    def test_initialization_and_reasoning_allow_lossless_protocol_normalization(self):
        from cfqg.co_explore_v03.trace import dumps
        reply = analysis()
        reply["root"]["atomic_roles"] = {"x": None, "others": ["A", "B"]}
        wrapped = {"response": result(targets=[target()])}
        raw = chr(96) * 3 + "json\n" + dumps(wrapped) + "\n" + chr(96) * 3
        model = ScriptedTransport({"analysis": [reply], "reasoning": [raw]})
        cfg = Config(search=Search(max_semantic_ops=0))
        with TemporaryDirectory() as directory:
            output = run(CLAIM, cfg, transport=model, output_dir=directory)
            self.assertEqual(output.status, "ok")
            self.assertEqual(output.usage["model_calls"], 3)
            node = read(output.output_dir, "semantic_graph.json")["nodes"][0]
            self.assertEqual(node["atomic_roles"], {"x": None, "others": []})
            self.assertEqual(node["participants"], reply["root"]["participants"])

    def test_format_retry_has_real_error_feedback_and_is_charged(self):
        class Capture(ScriptedTransport):
            def __init__(self):
                super().__init__({"analysis": ["{ broken", analysis()]})
                self.systems = []

            def request(self, call, call_id):
                self.systems.append(call.system)
                return super().request(call, call_id)

        model = Capture()
        cfg = Config(search=Search(max_semantic_ops=0), budget=Budget(max_model_calls=4))
        with TemporaryDirectory() as directory:
            output = run(CLAIM, cfg, output_dir=directory, transport=model)
            self.assertEqual(output.status, "ok")
            self.assertEqual(output.usage["model_calls"], 4)
            self.assertNotEqual(model.systems[0], model.systems[1])
            self.assertIn("Expecting property name", model.systems[1])
            self.assertIn("preserve valid content", model.systems[1])
