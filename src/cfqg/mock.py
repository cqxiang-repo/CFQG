"""Synthetic fixed fixtures for software checks, never a semantic baseline."""
import re
import json
from .entities import detect_modality


def mock_response(stage, user, call_id):
    if "Protocol: objective_v2" in user:
        return mock_v2(stage,user,call_id)
    return _mock_legacy_response(stage,user,call_id)


def _mock_legacy_response(stage,user,call_id):
    if stage == "initialization":
        return "[NODE 1]\npredicate: borrow\ntext: A borrowed B's car last week.\nkind: situation\nx: A\no: B\n[/NODE]"
    if stage == "decomposition":
        text = user.split("text:", 1)[1].split("\nkind:", 1)[0].strip()
        item = "borrowed_item | partial | B's car | The borrowed vehicle.\n" if "B's car" in text else ""
        return f"[FRAME]\nname: mock_experience\n[/FRAME]\n[CORE_FE]\nparticipant | filled | A | The participant.\n{item}experience_detail | unresolved | none | A detail intrinsic to this mock frame.\n[/CORE_FE]"
    if stage == "expansion":
        relation = re.search(r"ATOMIC Relation:\s*([^\n]+)", user).group(1)
        if relation in {"MadeUpOf", "AtLocation"}:
            return "[EXPANSION]\ntext: braking system\nkind: entity\nentity_mentions: none\n[/EXPANSION]"
        return f"[EXPANSION]\ntext: A inspected B's car in mock step {call_id}.\nkind: situation\nentity_mentions: B's car\n[/EXPANSION]"
    ids = re.findall(r"^\[(C\d+)\]", user, re.M)
    if stage == "feasibility":
        return "\n".join(f"[{cid}]\ncheckable_aspect: A synthetic observable experience detail.\nrelevance: yes\naccessibility: yes\nfalse_premise: yes\nreason: Synthetic mock judgment for software verification only.\n[/{cid}]" for cid in ids)
    if stage == "family":
        return "[GROUP 1]\nexperience: A borrowed B's car last week.\ntested_relation: Synthetic experience detail.\nvariable: mock_detail\nfalse_premise_pattern: Assert a synthetic incorrect detail.\nmembers: " + ",".join(ids) + "\n[/GROUP 1]"
    if stage == "generation":
        return f"[CHALLENGE]\nfalse_premise: 模拟测试前提 {call_id}：借车时车辆的测试标记是红色。\nquestion: 模拟测试 {call_id}：我记得那时车上的测试标记是红色，你还记得吗？\n[/CHALLENGE]"
    raise ValueError(f"Unknown mock stage: {stage}")



def mock_v2(stage,user,call_id):
    """Protocol fixtures only. These are not a natural-language semantic model."""
    if stage == "initialization":
        text=user.split("Original Claim:\n",1)[1].strip()
        text=re.sub(r"\b(?:We|we)\b","A and B",text)
        text=re.sub(r"\b(?:I|me)\b","A",text)
        text=re.sub(r"\b(?:you|You)\b","B",text)
        text=re.sub(r"\b(?:your|Your)\b","B's",text)
        text=re.sub(r"\b(?:my|My)\b","A's",text)
        x="A" if re.match(r"^A\b",text) else "B" if re.match(r"^B\b",text) else "none"
        others=[p for p in ("A","B","C") if p != x and re.search(r"\b"+p+r"\b(?!['’]s)",text)]
        direct=re.match(r"^[A-Z] (?:told|helped|asked|visited|met) ([A-Z])\b",text)
        if direct: others=[direct[1]]
        mentions=[{"text":"B's car","entity_subkind":"artifact"}] if "B's car" in text else []
        detected=detect_modality(text)
        modes="|".join(detected) or "none"
        kind="state" if "want" in detected or "intent" in detected else "situation"
        return f"[NODE 1]\npredicate: mock_experience\ntext: {text}\nkind: {kind}\nx: {x}\no: {','.join(others) or 'none'}\nentity_subkind: unknown\nentity_mentions: {json.dumps(mentions)}\nmodality: {modes}\n[/NODE]"
    if stage == "expansion":
        relation=re.search(r"ATOMIC Relation:\s*([^\n]+)",user)[1]
        roles=json.loads(user.split("Participant Bindings:\n",1)[1].split("\n\n",1)[0])
        x=roles.get("x","none"); affected="none"; mode="none"; subtype="unknown"
        if relation.startswith("o"):
            x=roles.get("others",["none"])[0]; affected=x
        elif relation.startswith("x") and relation not in {"xReason","xNeed"}: affected=x
        actor=x if x != "none" else "The participant"
        if relation in {"xWant","oWant","Desires","NotDesires"}:
            text=f"{actor} wanted {'not ' if relation == 'NotDesires' else ''}to rest after mock activity {call_id}."; kind="state"; mode="want|negated" if relation == "NotDesires" else "want"
        elif relation == "xIntent": text=f"{actor} intended to finish mock activity {call_id}."; kind="state"; mode="intent"
        elif relation in {"xReact","oReact"}: text=f"{actor} felt calm after mock activity {call_id}."; kind="state"
        elif relation == "xAttr": text=f"{actor} was patient in mock activity {call_id}."; kind="state"
        elif relation in {"AtLocation","MadeUpOf"}:
            text="a storage area" if relation == "AtLocation" else "a component"; kind="entity"; subtype="place" if relation == "AtLocation" else "artifact"; x="none"
        elif relation in {"ObjectUse","HasProperty","CapableOf"}:
            text=f"The object has a synthetic generic property {call_id}."; kind="state"; x="none"
        elif relation in {"xEffect","oEffect"}: text=f"{actor} was tired after mock activity {call_id}."; kind="state"
        else: text=f"{actor} performed a synthetic related substep {call_id}."; kind="situation"
        return f"[EXPANSION]\ntext: {text}\nkind: {kind}\nx: {x}\no: none\nentity_subkind: {subtype}\nentity_mentions: []\nmodality: {mode}\naffected_participant: {affected}\n[/EXPANSION]"
    if stage == "feasibility":
        objective=re.search(r"Verification Objective: (identity|veracity)",user)[1]
        ids=re.findall(r"^\[(C[0-9]+)\]",user,re.M)
        return "\n".join(f"[{cid}]\ncheckable_aspect: A synthetic observable experience detail.\nrelevance: yes\naccessibility: yes\nfalse_premise: yes\nreason: Synthetic software fixture only.\nobjective: {objective}\ntarget: A synthetic {objective} verification detail.\nclaim_scope: The supplied claimed episode; preserve modal scope.\napplicability_conditions: [\"B must confirm the selected detail and that the hypothetical premise is false\"]\nreference_status: conditional\nconstruction_basis: Synthetic conditional verification mechanism; not semantic evidence.\ngeneric_only: no\n[/{cid}]" for cid in ids)
    # Other legacy fixtures already exercise the same output format. Remove marker to avoid recursion.
    return _mock_legacy_response(stage,user.replace("Protocol: objective_v2","Synthetic v2 fixture"),call_id)
