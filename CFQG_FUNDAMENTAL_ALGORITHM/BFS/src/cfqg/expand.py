import json
from .graph_store import path_text


def expand_one(claim,graph,action,registry,llm,prompts):
    node=graph.nodes[action[0]];relation=registry.by_name[action[1]]
    system,user=prompts.render("expansion",original_claim=claim,source_node_text=node.text,source_node_kind=node.kind,
        participant_bindings=json.dumps(node.roles,ensure_ascii=False),source_status=node.epistemic_status,
        discovery_path=path_text(graph.path(node.id),graph),relation_name=action[1],
        relation_description=relation["description"],relation_constraints=relation["constraints"],
        allowed_target_kinds=", ".join(relation["allowed_target_kinds"]))
    return llm.call("expansion",system,user)
