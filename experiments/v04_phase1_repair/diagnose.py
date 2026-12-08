"""Run scripted semantic diagnostics, optionally with real offline local FGD."""
import argparse
import json
import re
from pathlib import Path
from socket import socket
from types import SimpleNamespace
from unittest.mock import patch

from cfqg.co_explore_v04 import Config, run
from cfqg.co_explore_v04.fgd import LocalFGD, configure
from cfqg.co_explore_v04.schema import FGDConfig
from cfqg.co_explore_v04.semantic import EPISODE


class ScriptedDiagnostic:
    mode = "scripted_diagnostic"
    model = "scripted-diagnostic"

    def __init__(self, case):
        self.pending = [("analysis", case["analysis"])]
        self.pending.extend(
            ("grounding" if row["action"][1] == EPISODE else "expansion", row["reply"])
            for row in case["operations"] if "reply" in row
        )

    def request(self, call, call_id):
        expected, response = self.pending.pop(0)
        if expected != call.stage:
            raise AssertionError(f"{call_id}: expected {expected}, got {call.stage}")
        return json.dumps(response, ensure_ascii=False), {}


def fake_parse(text):
    # This is deliberately an FE data-flow fixture, not an English FrameNet analyzer.
    trigger = re.search(r"\w+", text)
    return [SimpleNamespace(name="Fixture_frame", trigger=trigger[0], offset=trigger.start(),
                            values=(("Mention", trigger[0]),))] if trigger else []


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--local-fst")
    parser.add_argument("--nltk-data")
    args = parser.parse_args()
    if bool(args.local_fst) != bool(args.nltk_data):
        parser.error("Pass both local asset paths or neither.")
    config = Config()
    cases = json.loads(Path(__file__).with_name("cases.json").read_text(encoding="utf-8"))
    if args.local_fst:
        cases = cases[:2]
        config.fgd = FGDConfig(fst_path=args.local_fst, nltk_data=args.nltk_data)
        local = configure(config.fgd)
    else:
        local = LocalFGD(fake_parse, lambda frame: {"Mention": ("Core", "A literal test span"),
                                                   "Detail": ("Peripheral", "An unfilled test FE")},
                         version="fixture-v1")
    with patch.object(socket, "connect", side_effect=AssertionError("network disabled")), \
            patch.object(socket, "connect_ex", side_effect=AssertionError("network disabled")):
        for case in cases:
            model = ScriptedDiagnostic(case)
            result = run(case["claim"], config, claim_id=case["claim_id"], transport=model, local=local,
                         actions=[tuple(row["action"]) for row in case["operations"]], output_dir=args.output_dir)
            if model.pending:
                raise AssertionError(f"Unused model replies for {case['claim_id']}")
            if result.status not in {"completed", "completed_with_invalid_actions"}:
                raise AssertionError(f"{case['claim_id']}: {result.status}")
            fgd = result.fgd_events[0]
            print(case["claim_id"], result.status, result.calls.usage["model_calls"],
                  len(result.graph.nodes), fgd["status"], len(result.graph.slots), fgd["seconds"], flush=True)
            if args.local_fst and fgd["status"] not in {"fgd_ok", "fgd_partial"}:
                raise AssertionError(fgd["errors"])


if __name__ == "__main__":
    main()
