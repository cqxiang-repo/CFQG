from .entities import register_mentions
from .graph_store import path_text
from .llm_client import LLMError
from .parsers import ParseError,parse_decomposition


def decompose_node(claim,node,graph,llm,prompts,trace,cfg,step):
    if node.kind=="entity":node.decomposition_status="not_applicable";return
    if node.decomposition_status!="pending":return
    if trace.totals["calls_by_stage"].get("decomposition",0)>=cfg["decomposition"]["max_calls_per_claim"]:
        node.decomposition_status="skipped_budget";trace.event("decomposition_skipped_budget",node_id=node.id,step=step);return
    system,user=prompts.render("decomposition",original_claim=claim,predicate=node.predicate or "none",text=node.text,
        kind=node.kind,source_status=node.epistemic_status,optional_discovery_path="Discovery path: "+path_text(graph.path(node.id),graph))
    response=None
    try:
        response=llm.call("decomposition",system,user)
        frames,elements,specs,mentions=parse_decomposition(response.text,node.text)
    except (LLMError,ParseError) as exc:
        node.decomposition_status="failed"
        call_id=response.call_id if response else getattr(exc,"call_id",None)
        graph.decompositions[node.id]={"status":"failed","call_id":call_id,"error":str(exc)}
        trace.event("decomposition_failed",step=step,node_id=node.id,error=str(exc),call_id=call_id)
        return
    node.decomposition_status="completed"
    graph.decompositions[node.id]={"frames":frames,"frame_elements":elements,"open_slots":specs,"entity_mentions":mentions,"call_id":response.call_id}
    graph.add_slots(node,specs,step)
    register_mentions(graph,node,mentions,step,trace)
    trace.event("decomposition_completed",step=step,node_id=node.id,frames=frames,frame_elements=elements,open_slots=specs,entity_mentions=mentions,call_id=response.call_id)
