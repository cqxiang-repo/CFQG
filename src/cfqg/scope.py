"""Keep source-proposition scopes as provenance, never negate/modify a child by inheritance."""
from copy import deepcopy


def inherited_scopes(parent, relation, child):
    history = deepcopy(parent.inherited_scope)
    history.append({
        "source_node_id": parent.id,
        "source_text": parent.text,
        "source_epistemic_status": parent.epistemic_status,
        "source_local_modality": list(parent.local_modality),
        "relation": relation,
        "target_node_id": child.id,
        "target_text": child.text,
        "scope_extent": "source_proposition_only",
        "continuation_to_target": "uncertain",
        "changes_target_local_semantics": False,
    })
    return history


def epistemic_context(node):
    return {"epistemic_status": node.epistemic_status,
            "local_modality": node.local_modality, "inherited_scope": node.inherited_scope,
            "scope_rule": "Source modality is provenance; uncertain continuation never modifies this node."}
