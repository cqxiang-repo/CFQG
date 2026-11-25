from dataclasses import asdict
from .config import api_settings,resolve_path
from .schema import FeasibilityResult,PROTOCOL_VERSION,CONTRACT_REVISION
from .objectives import require_prediction
from .target_context import compact_candidate_context
from .utils import digest,read_json,write_json
from .parsers import parse_feasibility,ParseError
from .llm_client import LLMError


def validate_saved_result(raw):
    data=dict(raw)
    expected={"candidate_id","target","relevant","checkable","counterfactual_usable","reason","potentially_checkable"}
    if set(data)!=expected:raise ValueError("Wrong V4 feasibility cache fields")
    if not all(type(data[k]) is bool for k in ("relevant","checkable","counterfactual_usable","potentially_checkable")):raise ValueError("Invalid cached labels")
    if not all(isinstance(data[k],str) and data[k].strip() for k in ("candidate_id","target","reason")):raise ValueError("Invalid cached text")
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
    def attempt(batch, phase):
        ids=[c.id for c in batch]
        candidate_blocks="\n".join("[{}]\n{}\n[/{}]".format(c.id,compact_candidate_context(c),c.id) for c in batch)
        system,user=prompts.render("feasibility",verification_objective=objective,original_claim=claim,candidate_blocks=candidate_blocks)
        response=None
        trace.event("feasibility_batch_attempt",candidate_ids=ids,phase=phase)
        try:
            response=llm.call("feasibility",system,user)
            judgments=parse_feasibility(response.text,ids)
            trace.record_parse("feasibility",response.call_id,True)
            for item in judgments:
                results[item.candidate_id]=item
                if cfg["feasibility"]["use_cache"]:
                    write_json(cache_dir/(keys[item.candidate_id]+".json"),trace.scrub({"protocol_version":PROTOCOL_VERSION,
                        "contract_revision":CONTRACT_REVISION,"result":asdict(item),"source_call":response.call_id,"source_run":str(trace.directory)}))
            trace.jsonl("feasibility.jsonl",[results[c.id] for c in candidates if c.id in results])
            trace.event("feasibility_batch_completed",candidate_ids=ids,call_id=response.call_id,phase=phase)
            return True
        except (LLMError,ParseError) as exc:
            if isinstance(exc,ParseError):trace.record_parse("feasibility",response.call_id,False,error=str(exc))
            failure={"candidate_ids":ids,"call_id":response.call_id if response else getattr(exc,"call_id",None),
                     "reason":str(exc),"phase":phase}
            errors.append(failure)
            trace.jsonl("feasibility_errors.jsonl",errors)
            trace.event("feasibility_batch_failed",**failure)
            return False

    trace.jsonl("feasibility.jsonl",[results[c.id] for c in candidates if c.id in results])
    size=cfg["feasibility"]["batch_size"]
    for start in range(0,len(pending),size):
        batch=pending[start:start+size]
        if attempt(batch,"initial"):
            continue
        if cfg["feasibility"]["max_batch_retries"] and attempt(batch,"retry"):
            continue
        if len(batch)>1 and cfg["feasibility"]["split_on_failure"]:
            middle=len(batch)//2
            attempt(batch[:middle],"split_left")
            attempt(batch[middle:],"split_right")
    ordered=[results[c.id] for c in candidates if c.id in results]
    failed_ids=[c.id for c in candidates if c.id not in results]
    trace.jsonl("feasibility.jsonl",ordered)
    trace.jsonl("feasibility_errors.jsonl",errors)
    trace.manifest.update(feasibility_evaluated=len(ordered),feasibility_failed_ids=failed_ids,
                          feasibility_failed_count=len(failed_ids))
    trace.dump("run_manifest.json",trace.manifest)
    return ordered
