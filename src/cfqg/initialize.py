from .parsers import parse_initialization


def initialize_claim(record,graph,llm,prompts,trace):
    context=record.get("verification_context", "")
    system,user=prompts.render("initialization",original_claim=record["claim"],
                               optional_verification_context=("Verification context: "+context) if context else "")
    response=llm.call("initialization",system,user)
    result=parse_initialization(response.text)
    trace.set_prediction(result.objective)
    for data in result.nodes:
        node=graph.add_node(**data,creation_ref="initialization:"+response.call_id)
        graph.initial_roots.append(node.id)
    for a,relation,b in result.relations:
        graph.add_edge("N{}".format(a),"N{}".format(b),relation,"initial_structural",0)
    trace.dump("initialization.json",result)
    trace.dump("graph_initialization.json",graph.snapshot())
    trace.event("initialization_parsed",call_id=response.call_id,result=result)
    return result
