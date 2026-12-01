"""Offline search smoke test using the saved Pilot checkpoint and a synthetic claim."""
import argparse
import os
from pathlib import Path
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--dataset", required=True, type=Path)
    parser.add_argument("--checkpoint", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    with patch("socket.socket.connect", side_effect=AssertionError("Network access in offline smoke test")):
        smoke(args)


def smoke(args):
    import torch

    from cfqg.action_outcomes import read_jsonl
    from cfqg.utils import write_json

    from .__main__ import new_output
    from .afit import ActionScorer, make_encoder
    from .config import Settings
    from .data import source_hash
    from .runtime import make_decomposer, run_claim
    from .train import restore_dataset_model

    torch.set_num_threads(1)
    settings = Settings(args.config)
    settings.data["search"].update(policy="afit", max_expansions=5, max_fgd_nodes=6,
                                   challenge_enabled=True, challenge_k=3)
    encoder = make_encoder(settings, False)
    model, control, _ = restore_dataset_model(args.checkpoint, settings, encoder, False,
                                              args.dataset, saved_pilot=True)
    checkpoint_hash = source_hash(args.checkpoint)
    scorer = ActionScorer(model, encoder, settings.data["afit"]["score_chunk_size"])
    scorer.identity = {"kind": "saved_pilot_offline_smoke", "sha256": checkpoint_hash, "training": control}
    output = new_output(args.output, [args.dataset, args.checkpoint])
    run = output / "mock_school"
    claim = {"claim_id": "MOCK-002", "claim": "We attended the same elementary school."}
    manifest = run_claim(claim, run, settings, make_decomposer(settings, True), scorer, True)
    steps = read_jsonl(run / "steps.jsonl")
    summary = {"mode": "offline_smoke", "semantic_services": "mock", "checkpoint_sha256": checkpoint_hash,
               "steps_completed": sum(r["status"] == "complete" for r in steps),
               "scored_actions": sum(len(r["scores"]) for r in steps),
               "challenge_count": manifest["challenge_count"], "api_requests": manifest["totals"]["api_requests"],
               "search_status": manifest["search_status"], "generation_status": manifest["generation_status"],
               "online_fingerprint_matches": control["environment_version"] == settings.environment(False)}
    write_json(output / "smoke_summary.json", summary)
    if (summary["steps_completed"] != 5 or summary["scored_actions"] < 5 or summary["api_requests"] != 0 or
            not summary["challenge_count"] or summary["search_status"] != "complete"):
        raise RuntimeError(f"Mock checkpoint smoke test did not complete. See {output / 'smoke_summary.json'}")
    print(f"Offline checkpoint smoke test completed. See {output / 'smoke_summary.json'}")


if __name__ == "__main__":
    main()
