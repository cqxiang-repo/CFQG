"""Run explicit offline model fixtures with actual local FST, or record unavailable FGD."""
import argparse
import json
from pathlib import Path
from socket import socket
from unittest.mock import patch

from cfqg.co_explore_v04.coexplore import CoExploreConfig, CoExploreRun, FixtureTransport, REASON
from cfqg.co_explore_v04.fgd import configure
from cfqg.co_explore_v04.schema import FGDConfig, NodeDraft
from cfqg.co_explore_v03.model import estimate
from cfqg.utils import read_json, write_json


def probe(case, config, local, out):
    run = CoExploreRun(case["claim"], config, claim_id="context-probe", output_dir=None, local=local,
                       transport=FixtureTransport(case["replies"][:1]))
    assert run.initialize()
    first = json.dumps(run.reasoning_context(run.initial_delta()), ensure_ascii=False, separators=(",", ":"))
    for i in range(119):
        label = chr(97 + i // 26) + chr(97 + i % 26)
        draft = NodeDraft(text=f"A performed synthetic operation {label}.", kind="situation", x="A", others=[])
        # This deliberately constructs a large graph for input-size testing only.
        run.graph.admit(draft, run.graph.nodes["N0"], "Causes", 1, run.claim)
    big = json.dumps(run.reasoning_context(run.initial_delta()), ensure_ascii=False, separators=(",", ":"))
    assert first == big and len(run.graph.nodes) == 120
    write_json(out / "context_probe.json", dict(one_node_bytes=len(first.encode("utf-8")), graph_nodes=120,
        context_bytes=len(big.encode("utf-8")), estimated_tokens=estimate(REASON) + estimate(big),
        cache_on_root=run.fgd_events[0]["cached"], payload=json.loads(big)))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=Path("runs/co-exploration-offline"))
    parser.add_argument("--fst-path")
    parser.add_argument("--nltk-data")
    parser.add_argument("--device", default="cpu")
    args = parser.parse_args()
    if bool(args.fst_path) != bool(args.nltk_data):
        parser.error("Supply both local asset paths, or neither.")
    cfg = CoExploreConfig(fgd=FGDConfig(mode="eager_all", fst_path=args.fst_path,
                                       nltk_data=args.nltk_data, device=args.device))
    local = configure(cfg.fgd)
    cases = read_json(Path(__file__).with_name("cases.json"))
    with patch.object(socket, "connect", side_effect=AssertionError("offline")), \
            patch.object(socket, "connect_ex", side_effect=AssertionError("offline")):
        for case in cases:
            session = CoExploreRun(case["claim"], cfg, claim_id=case["id"], output_dir=args.output_dir, local=local,
                                   transport=FixtureTransport(case["replies"])).explore()
            snap = session.snapshot()
            print(case["id"], snap["status"], snap["outcome"], snap["usage"]["model_calls"],
                  [(f["node_id"], f["status"], len(f["slot_ids"])) for f in snap["fgd"]], flush=True)
            if snap["status"] != "completed":
                raise RuntimeError(f"Unfinished offline case: {case['id']}")
        probe(cases[0], cfg, local, args.output_dir)


if __name__ == "__main__":
    main()
