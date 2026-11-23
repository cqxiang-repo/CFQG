import json

from .graph_store import path_text


def expand_one(claim, graph, action, registry, llm, prompts):
    node_id, relation_name = action
    node, relation = graph.nodes[node_id], registry.by_name[relation_name]
    system, user = prompts.render("expansion", original_claim=claim, source_node_text=node.text, source_node_kind=node.kind,
                                  discovery_path=path_text(graph.path(node.id)), participant_bindings=json.dumps(node.roles, ensure_ascii=False),
                                  relation_name=relation_name, relation_meaning=relation["atomic_meaning_zh"],
                                  target_requirement=relation["tail_semantics"] + "\n" + relation["expansion_guard"],
                                  allowed_target_kinds=", ".join(registry.target_kinds(relation_name)),
                                  claim_context_relations=json.dumps(graph.claim_context_relations(), ensure_ascii=False),
                                  epistemic_context=json.dumps({"epistemic_status":node.epistemic_status,"modality":node.modality},ensure_ascii=False))
    return llm.call("expansion", system, user)
