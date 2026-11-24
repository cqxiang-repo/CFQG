import re
from .schema import ENTITY_TYPES
from .utils import has_span, normalize


def participant_present(text, participant):
    return bool(re.fullmatch(r"[A-Z](?:[0-9]+)?", participant or "") and
                re.search(r"(?<![A-Za-z0-9_])" + re.escape(participant) + r"(?![A-Za-z0-9_]|['’]s)", text))


def validate_roles(text, x, o):
    others = [] if o == "none" else [p.strip() for p in o.split(",")]
    if len(others) != len(set(others)) or x in others:
        raise ValueError("duplicate_or_overlapping_roles")
    if x != "none" and not participant_present(text, x):
        raise ValueError("unanchored_x")
    if any(not participant_present(text, p) for p in others):
        raise ValueError("unanchored_other")
    passive = re.match(r"^[A-Z] (?:was|were|is) .*?\bby ([A-Z])\b", text)
    active = re.match(r"^([A-Z]) (?:helped|told|asked|wanted|tried|planned|visited|borrowed|went|felt|said)\b", text)
    actor = passive[1] if passive else active[1] if active else None
    if x != "none" and actor and actor != x:
        raise ValueError("participant_direction_mismatch")
    return {"x":x, "others":others}


def valid_entity_span(text, mention):
    if not mention or mention not in text or not has_span(text, mention):
        return False
    if re.fullmatch(r"[A-Z](?:[0-9]+)?", mention):
        return False
    if re.fullmatch(r"(?:last |next )?(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday|week|month|year)|yesterday|tomorrow|today|red|blue|green|[0-9\W]+",mention,re.I):
        return False
    return not re.search(r"\b(?:wanted|tried|went|said|because)\b", mention, re.I)


def subtype_matches(actual, allowed):
    ancestors = {"tool": {"artifact", "object"}, "artifact": {"object"}}
    return bool(({actual} | ancestors.get(actual,set())) & set(allowed))


def register_mentions(graph, parent, mentions, step, trace):
    existing = {normalize(graph.nodes[e.target_id].text) for e in graph.edges
                if e.source_id == parent.id and e.edge_type == "entity_reference"}
    for mention in mentions:
        if mention.entity_type not in ENTITY_TYPES or not valid_entity_span(parent.text, mention.text):
            trace.event("entity_skipped", node_id=parent.id, mention=mention.text, reason="invalid_span_or_type")
            continue
        key = normalize(mention.text)
        if key in existing:
            continue
        child = graph.add_node(text=mention.text, kind="entity", entity_type=mention.entity_type,
            epistemic_status=parent.epistemic_status, atomic_depth=parent.atomic_depth, created_at_step=step,
            creation_ref="entity:"+parent.id, decomposition_status="not_applicable")
        graph.add_edge(parent.id,child.id,"entity_reference","entity_reference",step)
        existing.add(key)
        trace.event("entity_registered", parent_id=parent.id, node_id=child.id, mention=mention.text, entity_type=mention.entity_type)
