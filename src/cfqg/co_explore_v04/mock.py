"""Offline software fixtures and explicit replays of already archived claim analyses."""
import json
from pathlib import Path
import re

from cfqg.utils import read_json
from .analysis import shared_role_view
from .schema import names


class MockTransport:
    mode = "mock"
    model = "scripted-mock"

    def __init__(self, replay=None):
        self.replay = replay or {}
        if self.replay:
            self.mode = "mock_archive_replay"

    @classmethod
    def from_archive(cls, directory):
        roots = {}
        for path in sorted(Path(directory).glob("*__co_explore_v03.json")):
            record = read_json(path)
            graph = record["semantic_graph"]
            root = next(node for node in graph["nodes"] if node["id"] == graph["root_id"])
            claim = record["claim"]["original_claim"]
            roots[claim] = fixture_analysis(root["text"], root["kind"], root["atomic_roles"])
        if not roots:
            raise ValueError("No compatible v0.3 evidence snapshots found in --mock-replay.")
        return cls(roots)

    def request(self, call, call_id):
        if call.stage == "analysis":
            if self.replay and call.user not in self.replay:
                return json.dumps({"unsupported": "Claim has no archived fixture."}), {}
            data = self.replay.get(call.user) or surface_fixture(call.user)
        else:
            data = {"candidates": smoke_candidates(call.user)}
        return json.dumps(data, ensure_ascii=False), {}


def fixture_analysis(text, kind, legacy_roles):
    """Adapt an archived root to this phase's contract without tuning to any claim ID."""
    mutual = re.fullmatch(r"A claims to be B['’]s (.+?mate)\.?", text)
    if mutual:
        text = f"A and B were {mutual[1]}s."
    text = re.sub(r"^A claims that ", "", text)
    roles = names(text)
    x = legacy_roles["x"] if legacy_roles["x"] in roles else ("A" if "A" in roles else None)
    others = sorted(roles - {x}) if x else []
    return dict(text=text, kind=kind, x=x, others=others,
                situation_view=shared_role_view(text) if kind == "state" else None)


def surface_fixture(claim):
    # A surface-only fixture exercises file I/O when no recorded analysis is supplied.
    text = re.sub(r"^(?:我|I\b)", "A ", claim, flags=re.I).strip()
    text = re.sub(r"你|\byou\b", " B ", text, flags=re.I)
    return fixture_analysis(text, "state" if shared_role_view(text) else "situation", {"x": None})


def smoke_candidates(user):
    relation = re.search(r"^Relation: (\w+) \(Head → Tail\)$", user, re.M)
    if relation and relation[1] == "HasSubEvent":
        return [
            dict(text="A paid attention to an unexpected practical detail during the activity.",
                 kind="situation", x="A", others=[]),
            dict(text="A took a moment to understand how the activity was organized.",
                 kind="situation", x="A", others=[]),
        ]
    return []
