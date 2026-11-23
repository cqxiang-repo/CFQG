"""Deterministic contract checks, never a complete natural-language entailment judge."""
import re
from .entities import detect_modality, mention_text, participant_present
from .utils import has_span, normalize


def hard_admission(action, parsed, graph, registry, max_depth):
    source_id, relation_name = action
    source, relation = graph.nodes[source_id], registry.by_name[relation_name]
    result = {"accepted": False, "rejection_reason": None, "sanitized_entity_mentions": [], "warnings": [],
              "semantic_status": "rejected", "semantic_unverified": True}
    if parsed.get("no_expansion"):
        result.update(rejection_reason="no_tail", semantic_status="not_applicable", no_tail_reason=parsed["reason"])
        return result
    if not registry.eligible(source, relation, max_depth):
        result["rejection_reason"] = "illegal_action_structure"
    elif parsed["kind"] not in registry.target_kinds(relation_name):
        result["rejection_reason"] = "target_kind_not_allowed"
    elif normalize(parsed["text"]) in {"none", "null", ""} or normalize(parsed["text"]) == normalize(source.text):
        result["rejection_reason"] = "empty_or_identical_target"
    elif parsed["kind"] == "entity" and parsed["entity_mentions"]:
        result["rejection_reason"] = "entity_target_must_have_no_mentions"
    else:
        if registry.contract_version != "legacy_v1":
            text = parsed["text"]
            modes = set(parsed.get("modality", [])) | set(detect_modality(text))
            required = {"xWant":"want", "oWant":"want", "xIntent":"intent", "Desires":"want", "NotDesires":"want"}.get(relation_name)
            if required and (required not in modes or required not in detect_modality(text)):
                result["rejection_reason"] = "missing_relation_modality:" + required
            elif relation_name == "NotDesires" and "negated" not in modes:
                result["rejection_reason"] = "missing_aversion_negation"
            elif relation_name in {"xReact", "oReact"} and re.search(r"\b(?:sent|messaged|called|climbed|gave)\b|发消息|打电话|登顶", text, re.I):
                result["rejection_reason"] = "reaction_replaced_by_action"
            elif relation_name == "HasSubEvent" and re.search(r"\b(?:afterward|afterwards|later|next day)\b|后来|第二天|之后",text,re.I):
                result["rejection_reason"] = "subevent_replaced_by_later_event"
            elif parsed["kind"] == "entity" and parsed.get("entity_subkind", "unknown") == "unknown":
                result["rejection_reason"] = "entity_type_missing"
            if relation_name.startswith(("x", "o")) and relation_name not in {"xReason", "xNeed"}:
                expected = source.roles.get("others", []) if relation_name.startswith("o") else [source.roles.get("x")]
                affected = parsed.get("affected_participant", "none")
                if affected not in expected or not participant_present(text, affected):
                    result["rejection_reason"] = "affected_participant_mismatch"
                elif parsed.get("roles", {}).get("x") not in {"none", affected}:
                    result["rejection_reason"] = "tail_subject_role_mismatch"
            missing = set(detect_modality(text)) - set(parsed.get("modality", []))
            if missing:
                result["warnings"].append("modality_recovered:" + "|".join(sorted(missing)))
        if result["rejection_reason"]:
            return result
        result.update(accepted=True, semantic_status="uncertain")
        result["warnings"].append("semantic_unverified:requires_independent_review")
        seen = set()
        for mention in parsed["entity_mentions"]:
            span = mention_text(mention)
            key = normalize(span)
            if key in {"a", "b"} or key in seen:
                continue
            if has_span(parsed["text"], span):
                result["sanitized_entity_mentions"].append(mention)
                seen.add(key)
            else:
                result["warnings"].append(f"mention_not_in_target:{span}")
    return result
