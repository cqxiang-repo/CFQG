"""Prepare immutable, audited initialization once for all search policies."""
import argparse
import hashlib
from pathlib import Path

from .config import api_settings, load_config, resolve_path, validate_assets
from .dataset import load_claims
from .decompose import decompose_node
from .graph_store import GraphStore
from .initialize import initialize_claim
from .llm_client import BudgetExhausted, LLMClient
from .logging import TraceRecorder
from .metrics import decomposition_metrics
from .prompts import PromptLibrary
from .registry import Registry
from .schema import CONTRACT_REVISION, PROTOCOL_VERSION, plain
from .analysis_compatibility import shared_contracts_match
from .utils import core_code_digest, digest, read_json, safe_slug, write_json


class InitialDecompositionError(ValueError):
    pass


def build_initial_state(record, graph, cfg, llm, prompts, trace):
    initialize_claim(record, graph, llm, prompts, trace)
    for node_id in list(graph.initial_roots):
        decompose_node(record["claim"], graph.nodes[node_id], graph, llm, prompts, trace, cfg, 0)
    if len(graph.initial_roots) != 1:
        raise ValueError("Expected one initialized root")
    if graph.nodes[graph.initial_roots[0]].decomposition_status == "failed":
        raise InitialDecompositionError("Initial root decomposition failed")
    return graph.snapshot()


def shared_contract(cfg, registry, prompts, mock):
    api = api_settings(cfg, False)
    return {"protocol_version": PROTOCOL_VERSION, "contract_revision": CONTRACT_REVISION,
            "core_code_digest": core_code_digest(), "mock": bool(mock),
            "models": {s: cfg["model"][s] for s in ("initialization", "decomposition")},
            "sampling": {s: {"temperature": cfg["llm_sampling"][s + "_temperature"],
                             "output_limit": cfg["llm_sampling"]["max_output_tokens"][s]}
                         for s in ("initialization", "decomposition")},
            "endpoint": api["base_url"], "extra_body_digest": digest(api["extra_body"]),
            "extra_headers_digest": digest(api["extra_headers"]),
            "send_temperature": api["send_temperature"], "token_limit_field": api["token_limit_field"],
            "target_language": cfg["target_language"], "prompt_digests": prompts.versions,
            "registry_digest": registry.hash,
            "root_decomposition_enabled": cfg["decomposition"]["max_calls_per_claim"] > 0}


def state_digest(saved):
    return digest({key: saved[key] for key in
                   ("claim_id", "claim", "objective", "graph", "initial_usage", "shared_contract")})


def verify_shared_state(saved, record, cfg, registry, prompts, mock):
    if isinstance(saved, (str, Path)):
        saved = read_json(saved)
    if saved.get("claim_id") != record["claim_id"] or saved.get("claim") != record["claim"]:
        raise ValueError("Shared initial Claim does not match")
    if saved.get("state_hash") != state_digest(saved):
        raise ValueError("Shared initial state hash mismatch")
    if not shared_contracts_match(saved["shared_contract"], shared_contract(cfg, registry, prompts, mock)):
        raise ValueError("Shared initialization contract mismatch; no independent fallback")
    graph = GraphStore.from_snapshot(saved["graph"])
    if len(graph.initial_roots) != 1 or saved["objective"] not in {"identity", "veracity"}:
        raise ValueError("Invalid shared initial root/objective")
    if graph.nodes[graph.initial_roots[0]].decomposition_status != "completed":
        raise ValueError("Shared root decomposition must be completed")
    if any(n.atomic_depth != 0 or n.created_at_step != 0 for n in graph.nodes.values()):
        raise ValueError("Shared initial graph contains search descendants")
    usage = saved["initial_usage"]
    if usage.get("calls_by_stage") != {"initialization": 1, "decomposition": 1} or usage.get("calls") != 2:
        raise ValueError("Shared initialization must contain exactly two logical calls")
    source = Path(saved["source_run"])
    original = read_json(source / "run_manifest.json")
    if (original.get("status") != "shared_initial_complete" or original.get("totals") != usage
            or original.get("predicted_objective") != saved["objective"]
            or original.get("claim_id") != record["claim_id"]
            or original.get("original_claim") != record["claim"]):
        raise ValueError("Shared initialization provenance mismatch")
    if read_json(source / "shared_graph.json") != saved["graph"]:
        raise ValueError("Shared graph differs from its source run")
    return saved


def load_shared_states(directory, records, cfg, registry, prompts, mock):
    directory = Path(directory).resolve()
    manifest = read_json(directory / "manifest.json")
    if not shared_contracts_match(manifest.get("shared_contract", {}), shared_contract(cfg, registry, prompts, mock)):
        raise ValueError("Shared manifest contract mismatch")
    entries = {entry["claim_id"]: entry for entry in manifest["entries"]}
    if len(entries) != len(manifest["entries"]):
        raise ValueError("Duplicate shared Claim entries")
    states = {}
    for record in records:
        entry = entries.get(record["claim_id"])
        if not entry or entry.get("status") != "shared_initial_complete":
            raise ValueError("Shared initialization unavailable: " + record["claim_id"])
        path = (directory / entry["state_path"]).resolve()
        if not path.is_relative_to(directory):
            raise ValueError("Shared state path escapes its manifest directory")
        saved = verify_shared_state(path, record, cfg, registry, prompts, mock)
        if entry["state_hash"] != saved["state_hash"]:
            raise ValueError("Shared state does not match the manifest")
        states[record["claim_id"]] = saved
    return states, digest(manifest)


def prepare_initial_states(cfg, input_path, output, mock=False):
    records = load_claims(input_path, cfg["dataset"]["claim_field"], cfg["dataset"]["id_field"])
    registry = Registry(resolve_path(cfg, cfg["registry_path"]))
    prompts = PromptLibrary(resolve_path(cfg, cfg["prompts_path"]))
    validate_assets(cfg, registry, prompts)
    api_settings(cfg, not mock)
    contract = shared_contract(cfg, registry, prompts, mock)
    if not contract["root_decomposition_enabled"]:
        raise ValueError("Shared initialization requires a nonzero root decomposition budget")
    output = Path(output).resolve()
    source_hash = hashlib.sha256(Path(input_path).read_bytes()).hexdigest()
    manifest_path = output / "manifest.json"
    manifest = read_json(manifest_path) if manifest_path.exists() else {
        "shared_contract": contract, "source_file_sha256": source_hash,
        "claim_ids": [r["claim_id"] for r in records], "entries": [], "history": []}
    if (not shared_contracts_match(manifest["shared_contract"], contract) or manifest["source_file_sha256"] != source_hash
            or manifest["claim_ids"] != [r["claim_id"] for r in records]):
        raise ValueError("Shared preparation reuse requires the exact original input/contract")
    for record in records:
        folder = output / "claims" / (safe_slug(record["claim_id"]) + "_" + digest(record["claim_id"])[:8])
        state_path = folder / "initial_state.json"
        previous = next((e for e in manifest["entries"] if e["claim_id"] == record["claim_id"]), None)
        if previous and previous["status"] == "shared_initial_complete":
            saved = verify_shared_state(state_path, record, cfg, registry, prompts, mock)
            if saved["state_hash"] != previous["state_hash"]:
                raise ValueError("Shared immutable result was changed")
            continue
        if state_path.exists():
            raise ValueError("Unmanifested shared state; refusing to overwrite")
        attempt = 1
        while (folder / ("attempt_%03d" % attempt)).exists():
            attempt += 1
        run_dir = folder / ("attempt_%03d" % attempt)
        seed = int(digest([cfg["random_seed"], record["claim_id"]])[:16], 16)
        trace = TraceRecorder(run_dir, record, cfg, seed, registry, prompts, mock)
        graph = GraphStore()
        entry = {"claim_id": record["claim_id"], "status": "failed", "source_run": str(run_dir)}
        try:
            build_initial_state(record, graph, cfg, LLMClient(cfg, trace, mock), prompts, trace)
            if graph.nodes[graph.initial_roots[0]].decomposition_status != "completed":
                raise InitialDecompositionError("Shared root decomposition was skipped")
            trace.dump("shared_graph.json", graph.snapshot())
            trace.finish("shared_initial_complete")
            saved = {"claim_id": record["claim_id"], "claim": record["claim"],
                     "objective": trace.manifest["predicted_objective"], "graph": plain(graph.snapshot()),
                     "initial_usage": plain(trace.totals), "source_run": str(run_dir), "shared_contract": contract}
            saved["state_hash"] = state_digest(saved)
            verify_shared_state(saved, record, cfg, registry, prompts, mock)
            write_json(state_path, saved)
            entry.update(status="shared_initial_complete", state_path=str(state_path.relative_to(output)),
                         state_hash=saved["state_hash"])
        except (Exception, KeyboardInterrupt) as exc:
            trace.dump("graph_at_failure.json", graph.snapshot())
            status = "budget_exhausted" if isinstance(exc, BudgetExhausted) else "interrupted" if isinstance(exc, KeyboardInterrupt) else "failed"
            trace.finish(status, error=trace.scrub(str(exc)), **decomposition_metrics(graph))
            entry.update(status=status, error=trace.scrub(str(exc)))
            if isinstance(exc, KeyboardInterrupt):
                manifest["entries"] = [e for e in manifest["entries"] if e["claim_id"] != record["claim_id"]] + [entry]
                write_json(manifest_path, manifest)
                raise
        if previous:
            manifest.setdefault("history", []).append(previous)
        manifest["entries"] = [e for e in manifest["entries"] if e["claim_id"] != record["claim_id"]] + [entry]
        write_json(manifest_path, manifest)
    manifest["status"] = "complete" if all(e["status"] == "shared_initial_complete" for e in manifest["entries"]) else "completed_with_errors"
    write_json(manifest_path, manifest)
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description="Prepare shared initialization; complete this before running any policy")
    parser.add_argument("--config", required=True)
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--mock", action="store_true")
    args = parser.parse_args(argv)
    try:
        manifest = prepare_initial_states(load_config(args.config), Path(args.input).resolve(), args.output, args.mock)
        print("Shared states: {}; status: {}".format(len(manifest["entries"]), manifest["status"]))
        return 0 if manifest["status"] == "complete" else 1
    except (ValueError, OSError, KeyError) as exc:
        print("[ERROR] " + str(exc))
        return 2
