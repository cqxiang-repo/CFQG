from .parsers import parse_initialization,ParseError,InitializationError


def initialize_claim(record,graph,llm,prompts,trace):
    system,user=prompts.render("initialization",original_claim=record["claim"])
    response=llm.call("initialization",system,user)
    try:
        result=parse_initialization(response.text)
    except ParseError as exc:
        trace.record_parse("initialization",response.call_id,isinstance(exc,InitializationError),error=str(exc))
        raise
    trace.record_parse("initialization",response.call_id,True)
    trace.set_prediction(result.objective)
    for data in result.nodes:
        node=graph.add_node(**data,creation_ref="initialization:"+response.call_id)
        graph.initial_roots.append(node.id)
    trace.dump("initialization.json",result)
    trace.dump("graph_initialization.json",graph.snapshot())
    trace.event("initialization_parsed",call_id=response.call_id,result=result)
    return result
