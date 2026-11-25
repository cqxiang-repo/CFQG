"""Structural participant and verbatim entity anchoring; no semantic classifier."""
import re
from .utils import has_span, normalize

ID = r"[A-Z](?:[0-9]+)?"


def participant_present(text, participant):
    return bool(re.fullmatch(ID, participant or "") and
                re.search(r"(?<![A-Za-z0-9_])" + re.escape(participant) + r"(?![A-Za-z0-9_])", text))


def validate_roles(text, x, o, participant_roles):
    others = [] if o == "none" else [p.strip() for p in o.split(",")]
    if len(others) != len(set(others)) or x in others:
        raise ValueError("duplicate_or_overlapping_roles")
    if x != "none" and not participant_present(text, x):
        raise ValueError("unanchored_x")
    if any(not participant_present(text, p) for p in others):
        raise ValueError("unanchored_other")
    semantic = {}
    if participant_roles != "none":
        for entry in participant_roles.split(";"):
            pid, sep, role = entry.strip().partition("=")
            pid, role = pid.strip(), role.strip()
            if not sep or pid in semantic or not participant_present(text, pid) or not re.fullmatch(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*", role):
                raise ValueError("invalid_semantic_roles")
            semantic[pid] = role
    if any(p not in semantic for p in others):
        raise ValueError("other_missing_semantic_role")
    return {"x": x, "others": others, "semantic_roles": semantic}


def valid_entity_span(text, mention):
    return bool(mention and mention.strip() == mention and mention in text and has_span(text, mention)
                and not re.fullmatch(ID, mention))


def register_mentions(graph, parent, mentions, step, trace):
    existing = {normalize(graph.nodes[e.target_id].text) for e in graph.edges
                if e.source_id == parent.id and e.edge_type == "entity_reference"}
    for mention in mentions:
        if not valid_entity_span(parent.text, mention.text):
            raise ValueError("Unanchored entity mention")
        key = normalize(mention.text)
        if key in existing:
            continue
        child = graph.add_node(text=mention.text, kind="entity", epistemic_status=parent.epistemic_status,
            atomic_depth=parent.atomic_depth, created_at_step=step,
            creation_ref="entity:"+parent.id, decomposition_status="not_applicable")
        graph.add_edge(parent.id, child.id, "entity_reference", "entity_reference", step)
        existing.add(key)
        trace.event("entity_registered", parent_id=parent.id, node_id=child.id, mention=mention.text)
