from dataclasses import asdict
from .config import api_settings,resolve_path
from .schema import FeasibilityResult,PROTOCOL_VERSION,CONTRACT_REVISION
from .objectives import require_prediction
from .target_context import compact_candidate_context
from .utils import digest,read_json,write_json
from .parsers import parse_feasibility,ParseError
from .llm_client import LLMError


class FeasibilityError(RuntimeError):
    pass


def validate_saved_result(raw):
    data=dict(raw)
    expected={"candidate_id","target","relevant","verifier_can_check","false_premise_possible","conditions","reason","potentially_checkable"}
    if set(data)!=expected:raise ValueError("Wrong V3 feasibility cache fields")
    if not all(type(data[k]) is bool for k in ("relevant","verifier_can_check","false_premise_possible","potentially_checkable")):raise ValueError("Invalid cached labels")
    if not all(isinstance(data[k],str) and data[k].strip() for k in ("candidate_id","target","reason")):raise ValueError("Invalid cached text")
    if not isinstance(data["conditions"],list) or not all(isinstance(c,str) and c.strip() for c in data["conditions"]):raise ValueError("Invalid cached conditions")
    flag=data.pop("potentially_checkable");result=FeasibilityResult(**data)
    if result.potentially_checkable!=flag:raise ValueError("Invalid cached aggregation")
    return result


def cache_key(claim,objective,candidate,cfg,llm,prompts):
    return digest({"protocol_version":PROTOCOL_VERSION,"contract_revision":CONTRACT_REVISION,
        "claim":claim,"predicted_objective":objective,"compact_input":compact_candidate_context(candidate),
        "prompt_digest":prompts.versions["feasibility"],"model":cfg["model"]["feasibility"],
        "sampling":cfg["llm_sampling"],"api_parameters":cfg["api"]["extra_body"],
        "send_temperature":cfg["api"]["send_temperature"],"token_limit_field":cfg["api"]["token_limit_field"],
        "endpoint":api_settings(cfg,False)["base_url"],"mock":llm.mock})


def evaluate_in_batches(claim,candidates,objective,cfg,llm,prompts,trace):
    require_prediction(objective)
    results={};pending=[];errors=[];keys={}
    cache_dir=resolve_path(cfg,cfg["feasibility"]["cache_path"])
    for c in candidates:
        key=cache_key(claim,objective,c,cfg,llm,prompts);keys[c.id]=key
        recovered=getattr(trace,"recovered_evaluations",{}).get(c.id)
        if recovered is not None:
            results[c.id]=validate_saved_result(recovered);trace.event("feasibility_recovery_reused",candidate_id=c.id,charged_new_call=False);continue
        path=cache_dir/(key+".json")
        if cfg["feasibility"]["use_cache"] and path.exists():
            try:
                cached=read_json(path)
                if cached["contract_revision"]!=CONTRACT_REVISION or cached["protocol_version"]!=PROTOCOL_VERSION:raise ValueError("Old cache contract")
                item=dict(cached["result"]);item["candidate_id"]=c.id;results[c.id]=validate_saved_result(item)
                trace.event("feasibility_cache_hit",candidate_id=c.id,cache_key=key,source_run=cached["source_run"],charged_new_call=False);continue
            except (ValueError,KeyError,TypeError,OSError) as exc:trace.event("feasibility_cache_ignored",candidate_id=c.id,error=str(exc))
        pending.append(c)
    size=cfg["feasibility"]["batch_size"]
    for start in range(0,len(pending),size):
        batch=pending[start:start+size];ids=[c.id for c in batch]
        candidate_blocks="\n".join("[{}]\n{}\n[/{}]".format(c.id,compact_candidate_context(c),c.id) for c in batch)
        system,user=prompts.render("feasibility",verification_objective=objective,original_claim=claim,candidate_blocks=candidate_blocks)
        response=None
        try:
            response=llm.call("feasibility",system,user);judgments=parse_feasibility(response.text,ids)
            for item in judgments:
                results[item.candidate_id]=item
                if cfg["feasibility"]["use_cache"]:
                    write_json(cache_dir/(keys[item.candidate_id]+".json"),trace.scrub({"protocol_version":PROTOCOL_VERSION,
                        "contract_revision":CONTRACT_REVISION,"result":asdict(item),"source_call":response.call_id,"source_run":str(trace.directory)}))
            trace.event("feasibility_batch_completed",candidate_ids=ids,call_id=response.call_id)
        except (LLMError,ParseError) as exc:
            failure={"candidate_ids":ids,"call_id":response.call_id if response else getattr(exc,"call_id",None),"error":str(exc)}
            errors.append(failure);trace.event("feasibility_batch_failed",**failure)
    ordered=[results[c.id] for c in candidates if c.id in results]
    trace.jsonl("feasibility.jsonl",ordered);trace.jsonl("feasibility_errors.jsonl",errors)
    trace.manifest["feasibility_evaluated"]=len(ordered)
    if errors:raise FeasibilityError("Feasibility failed; no partial clustering. stage=feasibility call_id={} reason={}".format(errors[0]["call_id"],errors[0]["error"]))
    return ordered
