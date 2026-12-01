"""Synthetic providers for offline software tests."""
import json

from cfqg.llm_client import LLMResponse
from cfqg.mock import mock_response

from .fgd import Instance


def parser(text):
    if text == "MOCK_FORCE_FALLBACK":
        return []
    return [Instance("Mock_event", None, None, (("Participant", text.split()[0]),))]


def lookup(name):
    if name != "Mock_event":
        raise LookupError(name)
    return {"Participant": ("Core", "Participant in the synthetic instance"),
            "Time": ("Peripheral", "Time of the synthetic instance"),
            "Unexpressed": ("Core-Unexpressed", "Diagnostic role"),
            "Excluded": ("Extra-thematic", "Outside the synthetic instance")}


class MockLLM:
    def __init__(self, trace):
        self.trace = trace

    def call(self, stage, system, user):
        self.trace.check_call_budget(stage)
        record = self.trace.begin_call(stage, "synthetic-fixture", {}, system, user)
        if stage == "family":
            data = json.loads(user)
            decisions = []
            for entry in data["candidates"]:
                c = entry["candidate"]
                valid = c["anchor_role"] != "Participant"
                fid = next((f["id"] for f in data["families"] if
                            f["episode_id"] == entry["episode_id"] and
                            f["probe_mode"] == entry["probe_mode"]), None)
                decisions.append({"candidate_id": c["id"], "relevant": "yes",
                                  "checkable": "yes" if valid else "no",
                                  "counterfactual_usable": "yes" if valid else "no",
                                  "reason": "Synthetic feasibility fixture",
                                  "checkable_aspect": "Synthetic " + c["anchor_role"],
                                  "subject": entry["node_text"] if valid else None,
                                  "attribute": c["anchor_role"] if valid else None,
                                  "condition": "Synthetic condition" if valid else None,
                                  "match": (fid or "NEW:"+entry["probe_mode"]) if valid else None})
            text = json.dumps({"decisions": decisions})
        elif stage == "decomposition":
            text = json.dumps({"frame": None, "trigger": None, "elements": []})
        else:
            text = mock_response(stage, user, record["call_id"])
        self.trace.finish_call(record, {"mock": True}, text,
                               {"prompt_tokens": 0, "completion_tokens": 0}, 0)
        return LLMResponse(text, record["call_id"])
