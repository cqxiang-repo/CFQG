import json
from pathlib import Path
from .schema import PROTOCOL_VERSION,CONTRACT_REVISION
from .utils import read_json,write_json,write_jsonl


def nested_tuple(value):
    return tuple(nested_tuple(item) for item in value) if isinstance(value,list) else value


def reconstruct(directory,step):
    if step<0:raise ValueError("Negative prefix")
    state=None;expected=1
    for line in (Path(directory)/"events.jsonl").read_text(encoding="utf-8-sig").splitlines():
        event=json.loads(line)
        if event["event_type"]=="initial_state" and step==0:state=event["state"]
        if event["event_type"]=="step_completed":
            if event["step"]!=expected:raise ValueError("Nonconsecutive search log")
            expected+=1
            if event["step"]==step:state=event["state_after"];break
    if state is None:raise ValueError("Requested prefix does not exist")
    checkpoint=Path(directory)/"checkpoints"/("step_{:02d}.json".format(step))
    if checkpoint.exists() and read_json(checkpoint)!=state:raise ValueError("Checkpoint mismatch")
    return state


def require_current(manifest):
    if manifest.get("protocol_version")!=PROTOCOL_VERSION or manifest.get("contract_revision")!=CONTRACT_REVISION:
        raise ValueError("Cross-contract postprocessing is forbidden; use the original commit")


def replay_prefix(directory,step,cfg,output,run_postprocess=False,mock=False):
    from .graph_store import GraphStore
    directory,output=Path(directory),Path(output)
    if output.exists() and any(output.iterdir()):raise ValueError("Output must be separate/new")
    manifest=read_json(directory/"run_manifest.json")
    if run_postprocess:require_current(manifest)
    state=reconstruct(directory,step)
    if manifest.get("contract_revision")!=CONTRACT_REVISION or manifest.get("protocol_version")!=PROTOCOL_VERSION:
        write_json(output/"state_legacy_read_only.json",state)
        return {"step":step,"status":"legacy_read_only","source_protocol":manifest.get("protocol_version"),"output":str(output)}
    write_json(output/"state.json",state)
    graph=GraphStore.from_snapshot(state["graph"]);write_jsonl(output/"candidates.jsonl",graph.candidates(cfg["candidates"]))
    if not run_postprocess:return {"step":step,"status":"reconstructed","output":str(output)}
    from .recover import finish_saved_graph
    result=finish_saved_graph(directory,cfg,output,mock,state,require_failure=False)
    return {"step":step,"status":result["status"],"output":str(output)}
