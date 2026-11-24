"""Create a separate V4 config; never overwrite an old experiment configuration."""
from pathlib import Path
from .utils import read_json,write_json


def create_v4_config(source,output,root):
    source,output,root=Path(source).resolve(),Path(output).resolve(),Path(root).resolve()
    if source==output or output.exists():raise ValueError("V4 config must be a new separate file")
    old=read_json(source);new=read_json(root/"config.example.json")
    for key in ("api","model","llm_sampling","pricing","random_seed","logging"):
        if key in old:new[key]=old[key]
    for section in ("search","decomposition"):
        for key in new[section]:
            if key in old.get(section,{}):new[section][key]=old[section][key]
    for key in new["dataset"]:
        if key in old.get("dataset",{}):new["dataset"][key]=old["dataset"][key]
    dataset=Path(new["dataset"]["input_path"])
    if not dataset.is_absolute():new["dataset"]["input_path"]=str(source.parent/dataset)
    for key in ("registry_path","prompts_path","assets_manifest_path"):
        new[key]=str(root/new[key])
    new["output"]["root"]=str(root/"runs"/"auto_objective_v4")
    new["feasibility"]["cache_path"]=str(root/"cache"/"auto_objective_v4"/"feasibility")
    from .config import validate
    validate(new);write_json(output,new)
    return {"source":str(source),"output":str(output),"protocol_version":new["protocol_version"]}
