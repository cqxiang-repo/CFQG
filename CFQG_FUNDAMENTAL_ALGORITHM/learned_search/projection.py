"""Project an audited prefix onto the Initialization + ATOMIC online graph."""
from collections import Counter
from dataclasses import dataclass, field

from cfqg.admission import hard_admission
from cfqg.graph_store import GraphStore
from cfqg.schema import Edge, Node

from .contracts import PROJECTION_VERSION, TechnicalError, action_features, canonical_path


@dataclass
class ProjectedTrace:
    initial: dict
    steps: list[dict] = field(default_factory=list)
    removed_nodes: dict[str, str] = field(default_factory=dict)
    skipped_steps: list[dict] = field(default_factory=list)
    statistics: dict = field(default_factory=dict)


def require(condition, step, message):
    if not condition:
        raise TechnicalError(f"Projection step {step}: {message}")


def copy_node(node):
    return Node(**{**node, "decomposition_status": "pending"})


def project_trace(trajectory, registry, search):
    """Use only audited graph deltas and the same legality rules as online search."""
    depth_limit = search["max_atomic_depth"]
    attempts_limit = search["max_attempts_per_action"]
    raw = trajectory.initial["graph"]
    nodes = {n["id"]: n for n in raw["nodes"]}
    roots = raw["initial_roots"]
    require(len(roots) == 1 and set(roots) <= nodes.keys() and
            all(nodes[r]["created_at_step"] == nodes[r]["atomic_depth"] == 0
                and nodes[r]["epistemic_status"] == "asserted"
                and nodes[r]["kind"] in {"situation", "state"} for r in roots), 0,
            "invalid Initialization roots")
    graph = GraphStore()
    graph.initial_roots = list(roots)
    graph.nodes = {nid: copy_node(nodes[nid]) for nid in roots}
    initial_edges = {e["target_id"]: e for e in raw["edges"]}
    require(set(initial_edges) == set(nodes) - set(roots) and
            len(initial_edges) == len(raw["edges"]) and
            all(edge["edge_type"] == "entity_reference" for edge in initial_edges.values()),
            0, "unexpected non-Initialization node in the initial graph")
    projection = ProjectedTrace(graph.snapshot())
    projection.removed_nodes.update((nid, "legacy_entity_reference") for nid in initial_edges)
    counts, before_exposure, after_exposure = Counter(), Counter(), Counter()
    before_relations, after_relations = Counter(), Counter()
    budget = trajectory.manifest["budget"]
    same_legality_limits = (budget["max_atomic_depth"], budget["max_attempts_per_action"]) == (
        depth_limit, attempts_limit)
    for expected, item in enumerate(trajectory.steps, 1):
        step, action = item["step"], tuple(item["action"])
        event, selection = item["event"], item["selection"]
        require(step == expected and item["before"]["step"] == step - 1
                and item["after"]["step"] == step and selection["step"] == step
                and event["step"] == step and selection["pre_state_step"] == step - 1
                and tuple(event["selected_action"]) == tuple(selection["selected_action"]) == action,
                step, "noncausal step order or action")
        node_delta = {n["id"]: n for n in event["node_delta"]}
        edges = [Edge(**e) for e in event["edge_delta"]]
        atomic = [e for e in edges if e.edge_type == "atomic"]
        require(len(node_delta) == len(event["node_delta"]) and
                node_delta.keys() == {e.target_id for e in edges} and len(edges) == len(node_delta) and
                all(e.edge_type in {"atomic", "entity_reference"} and e.created_at_step == step
                    and node_delta[e.target_id]["created_at_step"] == step for e in edges) and
                not (node_delta.keys() & (graph.nodes.keys() | projection.removed_nodes.keys())),
                step, "invalid graph delta")
        require(item["outcome"] == event["outcome"] and event["outcome"] in {"accepted", "no_tail", "rejected"}
                and len(atomic) == int(event["outcome"] == "accepted")
                and event["admission_result"]["accepted"] == bool(atomic)
                and (atomic or not node_delta) and
                (not atomic or (atomic[0].source_id, atomic[0].relation) == action),
                step, "Expansion outcome and graph delta differ")

        archived_pool = [tuple(a) for a in selection["pre_step_action_pool"]]
        before_relations[action[1]] += 1
        before_exposure.update(r for _, r in archived_pool)
        require(action in archived_pool, step, "selected Action absent from the audited pool")
        reason = None
        if action[0] in projection.removed_nodes:
            reason = projection.removed_nodes[action[0]]
        else:
            require(action[0] in graph.nodes, step, "source unavailable at the time of selection")
            pool = registry.legal_actions(graph, counts, depth_limit, attempts_limit)
            if same_legality_limits:
                retained_pool = [a for a in archived_pool if a[0] in graph.nodes]
                require(pool == retained_pool, step, "projected and retained archived pools differ")
            source = graph.nodes[action[0]]
            require(selection["source_path"] == canonical_path(graph, source.id)
                    and selection["source_atomic_depth"] == source.atomic_depth
                    and selection["attempt_index"] == counts[action] + 1,
                    step, "projected source path, depth or attempt index differs")
            if action not in pool:
                reason = "projected_action_illegal"
            else:
                require(hard_admission(action, event["parsed_expansion"], graph, registry, depth_limit)
                        == event["admission_result"], step, "projected Admission differs")
                features = action_features(graph, action, registry, counts, depth_limit, attempts_limit)
                counts[action] += 1
                after_relations[action[1]] += 1
                after_exposure.update(r for _, r in pool)
                projection.steps.append({"historical_step": step, "projected_step": len(projection.steps) + 1,
                                         "action": features, "legal_action_pool": pool,
                                         "outcome": item["outcome"], "new_node": None, "edge": None})
        if reason:
            projection.skipped_steps.append({"historical_step": step, "action": list(action), "reason": reason})
        for ref in (e for e in edges if e.edge_type == "entity_reference"):
            projection.removed_nodes[ref.target_id] = "legacy_entity_reference"
        if atomic:
            edge = atomic[0]
            child = node_delta[edge.target_id]
            if reason:
                projection.removed_nodes[edge.target_id] = (
                    "projected_illegal_descendant" if reason.startswith("projected_")
                    else "legacy_entity_descendant")
            else:
                parsed = event["parsed_expansion"]
                roles = parsed.get("roles") or {"x": "none", "others": [], "semantic_roles": {}}
                require((child["text"], child["kind"], child["roles"]) ==
                        (parsed["text"], parsed["kind"], roles) and child["predicate"] is None
                        and child["epistemic_status"] == "hypothetical"
                        and child["atomic_depth"] == graph.nodes[edge.source_id].atomic_depth + 1,
                        step, "ATOMIC child differs from the online Admission contract")
                graph.nodes[child["id"]] = copy_node(child)
                graph.edges.append(edge)
                projection.steps[-1].update(new_node=child, edge=edge)

    projection.statistics = {
        "version": PROJECTION_VERSION,
        "initial_nodes_before": len(nodes), "initial_nodes_after": len(roots),
        "nodes_before": len(graph.nodes) + len(projection.removed_nodes), "nodes_after": len(graph.nodes),
        "actions_before": len(trajectory.steps), "actions_after": len(projection.steps),
        "removed_nodes_by_reason": dict(Counter(projection.removed_nodes.values())),
        "filtered_actions_by_reason": dict(Counter(s["reason"] for s in projection.skipped_steps)),
        "relations_before": dict(before_relations), "relations_after": dict(after_relations),
        "relation_exposure_before": dict(before_exposure), "relation_exposure_after": dict(after_exposure),
        "filtered_actions": projection.skipped_steps,
    }
    return projection
