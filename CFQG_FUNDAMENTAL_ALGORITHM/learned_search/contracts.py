"""The shared causal data contract used by online search and historical replay."""
from copy import deepcopy
from dataclasses import dataclass
from heapq import heappop, heappush
from itertools import count

from cfqg.schema import Candidate


PROJECTION_VERSION = "online-graph-projection-v1"
PREFIX_REPLAY_VERSION = "projected-prefix-replay-v2"
SAMPLE_CONTRACT_VERSION = "action-family-outcome-v2"
DATA_CONTRACTS = {"projection": PROJECTION_VERSION, "prefix_replay": PREFIX_REPLAY_VERSION,
                  "training_sample": SAMPLE_CONTRACT_VERSION}


class TechnicalError(ValueError):
    """An observation is incomplete or inconsistent."""


@dataclass(frozen=True)
class CandidateContext:
    candidate: Candidate
    node_text: str
    episode_id: str
    episode_scope: str
    probe_mode: str
    frame: str | None
    frame_source: str | None
    fe_type: str | None
    definition: str
    value: tuple[str, ...] | None
    extracted: bool
    source_action_id: str | None


def canonical_path(graph, node_id):
    """Minimize ATOMIC edges, breaking ties by discovery order and ID."""
    if node_id not in graph.nodes:
        raise TechnicalError(f"Unknown node {node_id}")
    incoming = {nid: [] for nid in graph.nodes}
    outgoing = {nid: [] for nid in graph.nodes}
    for edge in graph.edges:
        if edge.edge_type in {"atomic", "entity_reference"}:
            incoming[edge.target_id].append(edge)
            outgoing[edge.source_id].append(edge)
    queue, sequence = [], count()
    for node in graph.nodes.values():
        if not incoming[node.id]:
            heappush(queue, (0, ((node.created_at_step, node.id, ""),), node.id, next(sequence), ()))
    visited = set()
    while queue:
        depth, order, current, _, edges = heappop(queue)
        if current in visited:
            continue
        visited.add(current)
        if current == node_id:
            root_id = order[0][1]
            return [{"node_id": root_id, "text": graph.nodes[root_id].text, "relation": None}] + [
                {"node_id": e.target_id, "text": graph.nodes[e.target_id].text,
                 "relation": e.relation, "edge_type": e.edge_type} for e in edges
            ]
        for edge in outgoing[current]:
            if edge.target_id not in visited:
                new_order = order + ((edge.created_at_step, edge.target_id, edge.relation),)
                heappush(queue, (depth + (edge.edge_type == "atomic"), new_order, edge.target_id, next(sequence),
                                 edges + (edge,)))
    raise TechnicalError(f"No rooted path for {node_id}")


def action_features(graph, action, registry, counts, depth_limit, attempts_limit):
    node = graph.nodes[action[0]]
    return {
        "node_id": node.id, "node": node.text, "kind": node.kind,
        "roles": deepcopy(node.roles),
        "source": "hypothesis" if node.epistemic_status == "hypothetical" else "claim_asserted",
        "relation": action[1], "relation_definition": deepcopy(registry.by_name[action[1]]),
        "path": canonical_path(graph, node.id),
        "atomic_depth": node.atomic_depth, "depth_limit": depth_limit,
        "attempt_count": counts.get(action, 0), "attempt_limit": attempts_limit,
    }


def labels_for(before, observed):
    ids = [family["id"] for family in before]
    return {"new_family": int(bool(set(observed) - set(ids))),
            "overlap": [int(fid in observed) for fid in ids], "valid_mask": True}


def unknown_labels(before):
    return {"new_family": None, "overlap": [None] * len(before), "valid_mask": False}
