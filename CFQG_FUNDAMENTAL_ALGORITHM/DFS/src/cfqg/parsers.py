"""Strict frame_guided_v4 block protocols; no legacy field swallowing."""
import re
from .entities import validate_roles, valid_entity_span
from .schema import OBJECTIVES, InitializationResult, FrameDefinition, FrameElement, OpenSlotSpec, EntityMention, FeasibilityResult
from .utils import has_span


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
    try:
        return validate_roles(data["text"], data.pop("x"), data.pop("o"), data.pop("participant_roles"))
    except ValueError as exc:
        raise ParseError(str(exc)) from exc


def require_tags(parsed, expected):
    if [tag for tag, _ in parsed] != expected:
        raise ParseError("Expected exactly blocks: " + ", ".join(expected))


def parse_initialization(raw):
    parsed = blocks(raw)
    if parsed[0][0] == "ERROR":
        require_tags(parsed, ["ERROR"])
        raise InitializationError(fields(parsed[0][1], ["reason"])["reason"])
    require_tags(parsed, ["OBJECTIVE", "NODE 1"])
    objective = fields(parsed[0][1], ["type"])["type"]
    if objective not in OBJECTIVES:
        raise ParseError("Unknown objective")
    data = fields(parsed[1][1], ["predicate", "text", "kind", "x", "o", "participant_roles"])
    snake(data["predicate"])
    if data["kind"] not in {"situation", "state"}:
        raise ParseError("Initialization requires one proposition")
    data["roles"] = roles(data)
    return InitializationResult(objective, [data])


def rows(body, count):
    if body.strip() == "NONE":
        return []
    result = []
    for line in body.splitlines():
        if not line.strip():
            continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) != count or not all(parts):
            raise ParseError("Expected {} nonempty columns".format(count))
        result.append(parts)
    if not result:
        raise ParseError("Use NONE for an empty block")
    return result


def repair_terminal_entities_close(raw):
    """Append only a uniquely missing final tag; semantic validation stays strict."""
    if not isinstance(raw,str):
        return raw,False
    text=raw.rstrip()
    expected=["[FRAMES]","[/FRAMES]","[FRAME_ELEMENTS]","[/FRAME_ELEMENTS]",
              "[OPEN_SLOTS]","[/OPEN_SLOTS]","[ENTITIES]"]
    if re.findall(r"\[[^]\n]+\]",text)!=expected:
        return raw,False
    prefix,_,_=text.partition("[ENTITIES]")
    try:
        require_tags(blocks(prefix),["FRAMES","FRAME_ELEMENTS","OPEN_SLOTS"])
    except ParseError:
        return raw,False
    return text+"\n[/ENTITIES]",True


def parse_decomposition(raw, source_text):
    parsed = blocks(raw)
    require_tags(parsed, ["FRAMES", "FRAME_ELEMENTS", "OPEN_SLOTS", "ENTITIES"])
    frames, elements, slots, mentions = [], [], [], []
    for i, (fid, name, span, meaning) in enumerate(rows(parsed[0][1], 4), 1):
        if fid != "F{}".format(i):
            raise ParseError("Nonconsecutive local frame ID")
        snake(name)
        if span not in source_text or not has_span(source_text, span):
            raise ParseError("Unanchored evoking span")
        frames.append(FrameDefinition(fid, name, span, meaning))
    fids = {f.local_id for f in frames}
    anchors = {}
    for fid, role, value, meaning in rows(parsed[1][1], 4):
        snake(role)
        if fid not in fids or (fid, role) in anchors:
            raise ParseError("Unknown frame or duplicate element")
        element = FrameElement(fid, role, None if value == "none" else value, meaning)
        elements.append(element)
        anchors[fid, role] = element
    seen = set()
    for anchor, origin, target, constraint in rows(parsed[2][1], 4):
        match = re.fullmatch(r"(F[1-9][0-9]*)\.([a-z][a-z0-9]*(?:_[a-z0-9]+)*)", anchor)
        if not match or match.groups() not in anchors:
            raise ParseError("Unknown slot anchor")
        fid, role = match.groups()
        if origin not in {"unexpressed_element", "anchored_refinement"}:
            raise ParseError("Unknown slot origin")
        if (origin == "unexpressed_element") != (anchors[fid, role].value is None):
            raise ParseError("Slot origin contradicts anchor value")
        key = (fid, role, origin, target, constraint)
        if key in seen:
            raise ParseError("Duplicate open slot")
        seen.add(key)
        slots.append(OpenSlotSpec(fid, role, origin, target, constraint))
    seen = set()
    for (mention,) in rows(parsed[3][1], 1):
        if not valid_entity_span(source_text, mention):
            raise ParseError("Unanchored entity mention")
        if mention.casefold() in seen:
            raise ParseError("Duplicate entity mention")
        seen.add(mention.casefold())
        mentions.append(EntityMention(mention))
    return frames, elements, slots, mentions


def parse_expansion(raw):
    parsed = blocks(raw)
    if len(parsed) != 1:
        raise ParseError("Expected one expansion result")
    tag, body = parsed[0]
    if tag == "NO_EXPANSION":
        return {"no_expansion": True, **fields(body, ["reason"])}
    if tag != "EXPANSION":
        raise ParseError("Expected EXPANSION/NO_EXPANSION")
    entity = any(line.strip() == "kind: entity" for line in body.splitlines())
    data = fields(body, ["text", "kind"] if entity else ["text", "kind", "x", "o", "participant_roles"])
    if not entity:
        if data["kind"] not in {"situation", "state"}:
            raise ParseError("Invalid target kind")
        data["roles"] = roles(data)
    return data


def parse_feasibility(raw, candidate_ids):
    parsed = blocks(raw)
    require_tags(parsed, list(candidate_ids))
    results = []
    for cid, body in parsed:
        data = fields(body, ["target", "relevant", "checkable", "counterfactual_usable", "reason"])
        if data["target"].casefold() in {"none", "null"}:
            raise ParseError("A verification aspect is required")
        for name in ["relevant", "checkable", "counterfactual_usable"]:
            if data[name] not in {"yes", "no"}:
                raise ParseError("Expected lowercase yes/no")
            data[name] = data[name] == "yes"
        results.append(FeasibilityResult(candidate_id=cid, **data))
    return results


def parse_family_batch(raw, candidate_ids, existing_family_ids):
    parsed = blocks(raw)
    require_tags(parsed, ["ASSIGNMENTS", "NEW_FAMILIES"])
    assignments = rows(parsed[0][1], 2)
    if len(set(candidate_ids)) != len(candidate_ids) or [cid for cid, _ in assignments] != list(candidate_ids):
        raise ParseError("Assignments must cover batch IDs exactly once in input order")
    created = {}
    for nid, description in rows(parsed[1][1], 2):
        if not re.fullmatch(r"N[1-9][0-9]*", nid) or nid in created:
            raise ParseError("Invalid/duplicate local family ID")
        created[nid] = description
    used = set()
    for cid, target in assignments:
        if target not in existing_family_ids and target not in created:
            raise ParseError("Undefined family ID")
        if target in created:
            used.add(target)
    if used != set(created):
        raise ParseError("Unused new family definition")
    return assignments, created


def parse_challenge(raw, allowed_member_ids):
    parsed = blocks(raw)
    if len(parsed) != 1:
        raise ParseError("Expected one generation result")
    tag, body = parsed[0]
    if tag == "NO_CHALLENGE":
        return {"generation_status": "abstained", **fields(body, ["reason"])}
    if tag != "CHALLENGE":
        raise ParseError("Expected CHALLENGE/NO_CHALLENGE")
    data = fields(body, ["selected_candidate_id", "template", "verifier_fill_rule", "illustrative_example"])
    if data["selected_candidate_id"] not in allowed_member_ids:
        raise ParseError("Selected candidate is not a family member")
    placeholder = "[B_FILL_FALSE_DETAIL]"
    if data["template"].count(placeholder) != 1:
        raise ParseError("Template requires exactly one B-filled placeholder")
    for name in ("template", "verifier_fill_rule", "illustrative_example"):
        value = data[name]
        if not re.search(r"[A-Za-z]", value) or re.search(r"[\u4e00-\u9fff]", value) or value.lower() in {"none", "null"}:
            raise ParseError("Expected nonempty English output")
        allowed = placeholder if name == "template" else ""
        if re.search(r"\[[^]\n]*\]|\{[^{}\n]*\}|<[^<>\n]*>", value.replace(allowed, "") if allowed else value):
            raise ParseError("Unsupported placeholder")
    prefix, suffix = data["template"].split(placeholder)
    example = data["illustrative_example"]
    end = len(example) - len(suffix) if suffix else len(example)
    if not example.startswith(prefix) or not example.endswith(suffix) or end <= len(prefix) or not example[len(prefix):end].strip():
        raise ParseError("Illustrative example must fill the template with a nonempty value")
    return {"generation_status": "success", **data}
