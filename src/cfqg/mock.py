"""Synthetic V3 protocol fixtures, not semantic predictions or quality evidence."""
import json
import re


def mock_response(stage,user,call_id):
    if stage=="initialization":
        text=user.split("Claim:\n",1)[1].split("\nVerification context:",1)[0].strip()
        context=user.split("Verification context:",1)[1] if "Verification context:" in user else ""
        if text.lower() in {"???","nonsense","asdf"}:return "[ERROR]\nreason: No experiential proposition.\n[/ERROR]"
        lowered=text.lower()
        objective="ambiguous" if "help" in lowered and "paper" in lowered and not context else "identity" if any(w in lowered for w in ("classmate","your car","together")) or "shared" in context.lower() else "veracity"
        text=re.sub(r"\b(?:We|we)\b","A and B",text)
        text=re.sub(r"\b(?:I|me)\b","A",text)
        text=re.sub(r"\b(?:you|You)\b","B",text)
        text=re.sub(r"\b(?:your|Your)\b","B's",text)
        text=re.sub(r"\b(?:my|My)\b","A's",text)
        x="A" if text.startswith("A ") else "B" if text.startswith("B ") else "none"
        other="B" if text.startswith("A and B ") else "none"
        direct=re.match(r"^[A-Z] (?:helped|told|asked|visited) ([A-Z])\b",text)
        if direct:other=direct[1]
        kind="state" if re.search(r"\b(?:wanted|intended|wished)\b",text) else "situation"
        return "[OBJECTIVE]\ntype: {}\n[/OBJECTIVE]\n[NODE 1]\npredicate: synthetic_experience\ntext: {}\nkind: {}\nx: {}\no: {}\n[/NODE]".format(objective,text,kind,x,other)
    if stage=="decomposition":
        text=user.split("Target proposition:\n",1)[1].split("\nTarget predicate:",1)[0]
        entities=[]
        for phrase,kind in [("B's paper","artifact"),("B's car","artifact"),("a tent","artifact"),("graphics card","artifact"),("Riverside Primary School","place")]:
            if phrase in text:entities.append(phrase+" | "+kind)
        if "helped" in text and "B's paper" in text:
            frame="assisted_document_revision"
            fes="helper | filled | A | Person providing revision help.\nrecipient | filled | B | Person receiving help.\ndocument | partial | B's paper | Document being revised.\nrevision_aspect | unresolved | none | Substantive aspect revised."
        elif "classmates at Riverside Primary School" in text:
            frame="classmate_relationship";fes="shared_school | filled | Riverside Primary School | School shared by the classmates."
        elif "borrowed B's car" in text:
            frame="car_borrowing";fes="borrower | filled | A | The borrower.\noperating_condition | unresolved | none | Operating condition during the borrowing.\nborrowed_item | partial | B's car | The borrowed vehicle."
        else:
            frame="synthetic_experience";fes="experience_detail | unresolved | none | A detail intrinsic to the target proposition."
        return "[FRAME]\nname: {}\n[/FRAME]\n[CORE_FE]\n{}\n[/CORE_FE]\n[ENTITIES]\n{}\n[/ENTITIES]".format(frame,fes,"\n".join(entities) or "NONE")
    if stage=="expansion":
        relation=re.search(r"^Relation: ([^\n]+)",user,re.M)[1]
        roles=json.loads(re.search(r"^Source participants: (.+)",user,re.M)[1]);x=roles["x"]
        affected="none"
        if relation.startswith("o"):
            x=roles["others"][0];affected=x
        elif relation.startswith("x") and relation!="xReason":affected=x
        actor=x if x!="none" else "The participant"
        if relation in {"AtLocation","MadeUpOf"}:
            return "[EXPANSION]\ntext: {}\nkind: entity\nentity_type: {}\n[/EXPANSION]".format("a workshop" if relation=="AtLocation" else "a component","place" if relation=="AtLocation" else "artifact")
        if relation in {"xWant","oWant","Desires"}:text=actor+" wanted to rest.";kind="state"
        elif relation=="NotDesires":text="The person disliked discomfort.";kind="state"
        elif relation=="xIntent":return "[NO_EXPANSION]\nreason: This synthetic fixture has no supported purpose.\n[/NO_EXPANSION]"
        elif relation in {"xReact","oReact"}:text=actor+" felt calm.";kind="state"
        elif relation=="xAttr":text=actor+" was patient.";kind="state"
        elif relation in {"xEffect","oEffect"}:text=actor+" was tired.";kind="state"
        elif relation=="HasProperty":text="The object was durable.";kind="state"
        elif relation in {"ObjectUse","CapableOf"}:text="A used the object during a task.";kind="situation";x="A"
        else:text=actor+" checked a detail during synthetic step "+call_id+".";kind="situation"
        return "[EXPANSION]\ntext: {}\nkind: {}\nx: {}\no: none\naffected_participant: {}\n[/EXPANSION]".format(text,kind,x,affected)
    ids=re.findall(r"^\[(C[0-9]+)\]",user,re.M)
    if stage=="feasibility":
        chunks=[]
        for cid in ids:
            body=user.split("["+cid+"]",1)[1].split("[/"+cid+"]",1)[0]
            meaning=re.search(r"^Meaning: (.+)",body,re.M)[1]
            chunks.append("[{}]\ntarget: {}\nrelevant: yes\nverifier_can_check: yes\nfalse_premise_possible: yes\nconditions: [\"B must independently confirm the actual detail and the chosen premise is false\"]\nreason: Synthetic conditional software fixture only.\n[/{}]".format(cid,meaning,cid))
        return "\n".join(chunks)
    if stage=="family":
        return "[GROUP 1]\ntested_relation: A detail of the claimed experience.\nvariable: experience_detail\nfalse_premise_pattern: Substitute one incorrect experience detail.\nmembers: "+",".join(ids)+"\n[/GROUP 1]"
    if stage=="generation":
        return "[CHALLENGE]\nfalse_premise: The borrowed car's brakes were faulty.\nquestion: I remember my car's brakes being faulty that week; how did you manage the drive?\n[/CHALLENGE]"
    raise ValueError("Unknown stage: "+stage)
