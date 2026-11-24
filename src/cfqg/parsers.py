"""Strict minimal_prompt_v3 block protocols; no legacy field swallowing."""
import json
import re
from collections import Counter
from .entities import validate_roles, valid_entity_span
from .schema import OBJECTIVES, ENTITY_TYPES, InitializationResult, CoreFE, EntityMention, FeasibilityResult, ChallengeFamily


class ParseError(ValueError):
    pass


class InitializationError(ParseError):
    pass


def blocks(raw):
    if not isinstance(raw,str) or not raw.strip():
        raise ParseError("Empty response")
    raw=raw.strip(); result=[]; cursor=0
    pattern=re.compile(r"\[([A-Z][A-Z0-9_]*(?: [1-9][0-9]*)?)\]\s*\n(.*?)\n\[/([A-Z][A-Z0-9_]*(?: [1-9][0-9]*)?)\]",re.S)
    for m in pattern.finditer(raw):
        if raw[cursor:m.start()].strip():raise ParseError("Unexpected text outside blocks")
        tag,body,close=m.groups()
        if close != ("NODE" if tag.startswith("NODE ") else tag):raise ParseError("Mismatched block tags")
        result.append((tag,body));cursor=m.end()
    if not result or raw[cursor:].strip():raise ParseError("Malformed or extra response text")
    return result


def fields(body,names):
    lines=[line.strip() for line in body.splitlines() if line.strip()]
    if len(lines)!=len(names):raise ParseError("Expected exactly fields: "+", ".join(names))
    result={}
    for name,line in zip(names,lines):
        key,sep,value=line.partition(":")
        if not sep or key!=name or not value.strip():raise ParseError("Expected field in order: "+name)
        result[name]=value.strip()
    return result


def snake(value):
    if not re.fullmatch(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*",value):raise ParseError("Expected lowercase snake_case")


def roles(data):
    try:return validate_roles(data["text"],data.pop("x"),data.pop("o"))
    except ValueError as exc:raise ParseError(str(exc)) from exc


def parse_initialization(raw):
    parsed=blocks(raw)
    if parsed[0][0]=="ERROR":
        if len(parsed)!=1:raise ParseError("ERROR must be the only block")
        raise InitializationError(fields(parsed[0][1],["reason"])["reason"])
    if parsed[0][0]!="OBJECTIVE":raise ParseError("OBJECTIVE must precede NODE blocks")
    objective=fields(parsed[0][1],["type"])["type"]
    if objective not in OBJECTIVES:raise ParseError("Unknown objective")
    nodes=[];relations=[]
    for position,(tag,body) in enumerate(parsed[1:],1):
        if tag=="RELATIONS" and position==len(parsed)-1 and nodes:
            for line in body.splitlines():
                parts=[p.strip() for p in line.split("|")]
                if len(parts)!=3 or not parts[0].isdigit() or not parts[2].isdigit():raise ParseError("Malformed initial relation")
                a,relation,b=int(parts[0]),parts[1],int(parts[2]);snake(relation)
                if not 1<=a<=len(nodes) or not 1<=b<=len(nodes) or a==b:raise ParseError("Invalid initial relation indices")
                relations.append((a,relation,b))
            if not relations or len(relations)!=len(set(relations)):raise ParseError("Empty/duplicate initial relations")
            continue
        if tag!="NODE {}".format(len(nodes)+1):raise ParseError("Nonconsecutive NODE numbering")
        data=fields(body,["predicate","text","kind","x","o"]);snake(data["predicate"])
        if data["kind"] not in {"situation","state"}:raise ParseError("Initialization cannot emit entities")
        data["roles"]=roles(data);nodes.append(data)
    if not nodes:raise ParseError("Initialization requires at least one proposition")
    return InitializationResult(objective,nodes,relations)


def parse_decomposition(raw,source_text):
    parsed=blocks(raw)
    if [tag for tag,_ in parsed]!=["FRAME","CORE_FE","ENTITIES"]:raise ParseError("Expected FRAME, CORE_FE, ENTITIES")
    frame=fields(parsed[0][1],["name"])["name"];snake(frame)
    elements=[];seen=set()
    if parsed[1][1].strip()!="NONE":
        for line in parsed[1][1].splitlines():
            parts=[p.strip() for p in line.split("|")]
            if len(parts)!=4 or not all(parts):raise ParseError("CORE_FE needs exactly four columns")
            role,status,value,meaning=parts;snake(role)
            if role in seen or status not in {"filled","partial","unresolved"}:raise ParseError("Invalid/duplicate FE")
            if (status=="unresolved")!=(value=="none"):raise ParseError("Only unresolved FE uses none")
            seen.add(role);elements.append(CoreFE(role,status,None if value=="none" else value,meaning))
    mentions=[];seen=set()
    if parsed[2][1].strip()!="NONE":
        for line in parsed[2][1].splitlines():
            parts=[p.strip() for p in line.split("|")]
            if len(parts)!=2 or parts[1] not in ENTITY_TYPES or not valid_entity_span(source_text,parts[0]):raise ParseError("Invalid entity span/type")
            if parts[0].casefold() in seen:raise ParseError("Duplicate entity span")
            seen.add(parts[0].casefold());mentions.append(EntityMention(*parts))
    return frame,elements,mentions


def parse_expansion(raw):
    parsed=blocks(raw)
    if len(parsed)!=1:raise ParseError("Expected one Expansion result")
    tag,body=parsed[0]
    if tag=="NO_EXPANSION":return {"no_expansion":True,**fields(body,["reason"])}
    if tag!="EXPANSION":raise ParseError("Expected EXPANSION/NO_EXPANSION")
    entity=any(line.strip()=="kind: entity" for line in body.splitlines())
    data=fields(body,["text","kind","entity_type"] if entity else ["text","kind","x","o","affected_participant"])
    if entity:
        if data["entity_type"] not in ENTITY_TYPES:raise ParseError("Invalid entity_type")
    else:
        if data["kind"] not in {"situation","state"}:raise ParseError("Invalid target kind")
        data["roles"]=roles(data)
        affected=data["affected_participant"]
        if affected!="none" and not re.fullmatch(r"[A-Z](?:[0-9]+)?",affected):raise ParseError("Invalid affected participant")
    return data


def parse_feasibility(raw,candidate_ids):
    parsed=blocks(raw)
    if [tag for tag,_ in parsed]!=list(candidate_ids):raise ParseError("Feasibility IDs must match exact input order")
    results=[]
    for cid,body in parsed:
        data=fields(body,["target","relevant","verifier_can_check","false_premise_possible","conditions","reason"])
        if data["target"].casefold() in {"none","null"}:raise ParseError("A verification aspect is required")
        for name in ["relevant","verifier_can_check","false_premise_possible"]:
            if data[name] not in {"yes","no"}:raise ParseError("Expected lowercase yes/no")
            data[name]=data[name]=="yes"
        try:
            conditions=json.loads(data["conditions"])
            if not isinstance(conditions,list) or not all(isinstance(c,str) and c.strip() for c in conditions):raise ValueError("conditions must be a JSON string array")
        except (ValueError,TypeError) as exc:raise ParseError(str(exc)) from exc
        data["conditions"]=conditions
        results.append(FeasibilityResult(candidate_id=cid,**data))
    return results


def parse_families(raw,candidate_ids):
    parsed=blocks(raw);families=[];members=[];positions={cid:i for i,cid in enumerate(candidate_ids)};first=[]
    if len(positions)!=len(candidate_ids):raise ParseError("Duplicate input IDs")
    for i,(tag,body) in enumerate(parsed,1):
        if tag!="GROUP {}".format(i):raise ParseError("Nonconsecutive GROUP numbering")
        data=fields(body,["tested_relation","variable","false_premise_pattern","members"]);snake(data["variable"])
        group=[p.strip() for p in data["members"].split(",")]
        if not group or any(cid not in positions for cid in group):raise ParseError("Unknown/empty Family members")
        members.extend(group);first.append(min(positions[cid] for cid in group));data["members"]=group
        families.append(ChallengeFamily(id="F{}".format(i),**data))
    if Counter(members)!=Counter(candidate_ids):raise ParseError("Family members must partition eligible candidates exactly")
    if first!=sorted(first):raise ParseError("Family order must follow first input occurrence")
    return families


def parse_challenge(raw):
    parsed=blocks(raw)
    if len(parsed)!=1:raise ParseError("Expected one generation result")
    tag,body=parsed[0]
    if tag=="NO_CHALLENGE":return {"generation_status":"abstained",**fields(body,["reason"])}
    if tag!="CHALLENGE":raise ParseError("Expected CHALLENGE/NO_CHALLENGE")
    data=fields(body,["false_premise","question"])
    for value in data.values():
        if re.search(r"\{.+?\}|<[^>]+>|\b(?:TODO|TBD|SET_[A-Z_]+)\b",value):raise ParseError("Unfilled placeholder")
        if not re.search(r"[A-Za-z]",value) or re.search(r"[\u4e00-\u9fff]",value):raise ParseError("Expected English challenge text")
        if value.lower() in {"none","null"}:raise ParseError("Empty challenge value")
    return {"generation_status":"success",**data}
