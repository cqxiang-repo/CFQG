"""Explicit config migration preserving endpoint, credentials and experiment settings."""
from pathlib import Path
from .utils import read_json, write_json


def migrate_config(path, protocol, template_root):
    if protocol not in {"legacy_v1","objective_v2"}:
        raise ValueError("Choose legacy_v1 or objective_v2")
    path,root=Path(path).resolve(),Path(template_root).resolve()
    original=read_json(path)
    template=read_json(root/("config.example.json" if protocol=="objective_v2" else "config.legacy_v1.json"))
    cfg=dict(original)
    cfg["protocol_version"]=protocol
    for key in ("dataset","search","candidates","generation"):
        cfg[key]={**template[key],**original.get(key,{})}
    cfg["dataset"].setdefault("default_verification_objective","identity")
    cfg["registry_path"]=template["registry_path"]
    cfg["prompts_path"]=template["prompts_path"]
    if protocol=="legacy_v1":
        for key in ("include_filled_anchors","direct_claim_targets","exact_evaluation_dedup"):
            cfg["candidates"][key]=False
    backup=path.with_name(path.stem+".pre_repair.local.json")
    if not backup.exists():
        backup.write_bytes(path.read_bytes())
    write_json(path,cfg)
    return {"protocol_version":protocol,"backup":str(backup),"config":str(path)}
