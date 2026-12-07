"""Deterministic software fixture, independent of provider and corpus assets."""
import json

from .trace import dumps


class ScriptedTransport:
    model = "scripted-mock"

    def __init__(self, responses=None):
        self.responses = {stage: iter(items) for stage, items in (responses or {}).items()}
        self.calls = []

    def request(self, call, call_id):
        data = json.loads(call.user)
        self.calls.append((call.stage, data))
        if call.stage in self.responses:
            try:
                draft = next(self.responses[call.stage])
            except StopIteration as exc:
                raise AssertionError(f"Unexpected fixture call {call.stage}") from exc
            if isinstance(draft, Exception):
                raise draft
        else:
            draft = self.default(call.stage, data)
        response = draft if isinstance(draft, str) else dumps(draft)
        return response, {"prompt_tokens": call.input_tokens, "completion_tokens": max(1, len(response) // 4)}

    def default(self, stage, data):
        if stage == "analysis":
            claim = data["claim"]
            return {"root": {"text": claim[:300], "kind": "situation", "participants": {"claimant": ["A"]},
                             "atomic_roles": {"x": "A", "others": []}, "object_refs": []},
                    "entities": [{"id": "A", "label": "声明者", "kind": "person"},
                                 {"id": "B", "label": "核验者", "kind": "person"}],
                    "commitments": [{"id": "draft1", "text": claim[:300], "source_span": claim[:300]}],
                    "disclosed_information": [], "unresolved_interpretations": [],
                    "verifier_relation": "未说明", "scope_status": "supported"}
        if stage == "expansion":
            return {"candidates": []}
        if stage == "fgd_fallback":
            return {"slots": []}
        if stage == "generation":
            return {"challenges": [{
                "target_id": target["id"], "mode": "private_template",
                "false_premise": "当时最常用的是【确认错误的实例】。",
                "utterance": "还记得当时最常用的【确认错误的实例】吗？",
                "usage_conditions": ["核验者确认填入的实例不适用。"], "expected_response": "可能纠正或表示不确定。",
                "model_reference_fact": None, "truth_status": "requires_user_confirmation"
            } for target in data["targets"][:data["max_challenges"]]], "rejected": []}
        target = self.target()
        if stage == "reasoning":
            return {"continuations": [], "new_paths": [],
                    "direct_targets": [target] if data["delivery"]["reuse_type"] == "root" else []}
        if stage == "agent":
            return {"memory": "Fixture completed.", "targets": [target], "action": None, "inspect_node": None}
        return {"targets": [] if data["existing_targets"] else [target]}

    @staticmethod
    def target(ref="N0"):
        return {"proposition_schema": "实际经历中具有代表性的具体实例", "semantic_refs": [ref],
                "commitment_refs": ["c1"], "knowledge_basis": "实际参与可能接触当时使用的实例",
                "alternative_access": "其他人可能从转述得知", "added_conditions": [
                    {"kind": "verifier_access", "text": "B 能确认实例适用范围", "source_refs": ["c1"]}],
                "construction_mode": "private_template", "counterfactual_strategy": "替换为 B 确认错误的实例"}
