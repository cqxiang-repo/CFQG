"""Deterministic synthetic fixtures only; never a semantic model or evidence."""
import json
import re


def block(tag,body):
    return "[{}]\n{}\n[/{}]".format(tag,body, "NODE" if tag.startswith("NODE ") else tag)


def decomposition_fixture(text):
    if "helped B revise B's paper" in text:
        return ("F1 | assistance | helped | Helping with an expressed activity\nF2 | document_revision | revise | The explicitly embedded revision activity",
            "F1 | helper | A | Person helping\nF1 | beneficiary | B | Person receiving assistance\nF1 | assisted_activity | revise B's paper | Activity assisted\nF2 | document | B's paper | Document involved",
            "F1.assisted_activity | anchored_refinement | specific way A helped with the revision | A helped B revise B's paper\nF2.document | anchored_refinement | specific aspect of the paper addressed | B's paper is specified but its revision aspect is not", "B's paper")
    if "gave B feedback" in text:
        return ("F1 | feedback | feedback | Giving feedback",
            "F1 | feedback_content | none | Content conveyed by the feedback",
            "F1.feedback_content | unexpressed_element | content of the feedback A gave B | A gave B feedback", "NONE")
    if "classmates" in text or "classmate" in text:
        specific="Experimental Primary School" in text
        school="Experimental Primary School" if specific else "elementary school"
        if school not in text:
            return ("F1 | classmate_relationship | classmate | Shared classmate relationship","NONE","NONE","NONE")
        return ("F1 | classmate_relationship | "+("classmates" if "classmates" in text else "classmate")+" | Shared school relationship",
            "F1 | shared_school | "+school+" | School shared by the classmates",
            "NONE" if specific else "F1.shared_school | anchored_refinement | specific shared school identity | elementary school",school)
    if "borrowed B's car" in text:
        return ("F1 | borrowing | borrowed | Temporarily taking an item on loan",
            "F1 | borrowed_item | B's car | Vehicle borrowed\nF1 | return_arrangement | none | Arrangement intrinsic to the loan",
            "F1.return_arrangement | unexpressed_element | agreed return arrangement for B's car | A borrowed B's car", "B's car")
    return "NONE","NONE","NONE","NONE"


def mock_response(stage,user,call_id):
    if stage=="initialization":
        text=user.split("Claim:\n",1)[1].strip()
        if text.lower() in {"???","nonsense","asdf"}:
            return block("ERROR","reason: Unreadable claim.")
        objective="identity" if "classmate" in text.lower() else "veracity"
        text=re.sub(r"\b(?:We|we)\b","A and B",text)
        text=re.sub(r"\b(?:I|me)\b","A",text)
        text=re.sub(r"\b(?:you|You)\b","B",text)
        text=re.sub(r"\b(?:your|Your)\b","B's",text)
        text=re.sub(r"\b(?:my|My)\b","A's",text)
        # Explicit protocol fixtures, not a production role/meaning classifier.
        participant_fixtures={
            "I returned your lost basketball to you.":("A returned B's lost basketball to B.","A","B","A=returner; B=owner_and_recipient"),
            "You bought an item from me on eBay.":("B bought an item from A on eBay.","B","A","B=buyer; A=seller"),
            "You sold me a brand new BMW.":("B sold A a brand new BMW.","B","A","B=seller; A=buyer"),
            "You hid your dinosaur model pieces in the sandbox to keep me busy.":("B hid B's dinosaur model pieces in the sandbox to keep A busy.","B","A","B=hider_and_owner; A=beneficiary"),
            "You told me you made the game settings harder.":("B told A that B made the game settings harder.","B","A","B=reporter; A=recipient")}
        original=user.split("Claim:\n",1)[1].strip()
        if original in participant_fixtures:
            text,x,other,semantic=participant_fixtures[original]
            return block("OBJECTIVE","type: veracity")+"\n"+block("NODE 1","predicate: synthetic_claim\ntext: {}\nkind: situation\nx: {}\no: {}\nparticipant_roles: {}".format(text,x,other,semantic))
        x="A" if text.startswith("A ") else "none"
        other="B" if text.startswith("A and B ") or "helped B" in text or "gave B feedback" in text else "none"
        semantic=[]
        for pid in ("A","B","C","D"):
            if re.search(r"\b"+pid+r"\b",text):
                role="helper" if pid=="A" and "helped B" in text else "beneficiary" if pid=="B" and "helped B" in text else "co_classmate" if "classmate" in text else "document_owner" if pid=="B" and "B's" in text and other=="none" else "participant"
                semantic.append(pid+"="+role)
        kind="state" if "wanted" in text else "situation"
        return block("OBJECTIVE","type: "+objective)+"\n"+block("NODE 1","predicate: synthetic_claim\ntext: {}\nkind: {}\nx: {}\no: {}\nparticipant_roles: {}".format(text,kind,x,other,"; ".join(semantic) or "none"))
    if stage=="decomposition":
        text=re.search(r"^Target node: (.+)",user,re.M)[1]
        values=decomposition_fixture(text)
        return "\n".join(block(tag,value) for tag,value in zip(("FRAMES","FRAME_ELEMENTS","OPEN_SLOTS","ENTITIES"),values))
    if stage=="expansion":
        relation=re.search(r"^ATOMIC relation: ([^\n]+)",user,re.M)[1]
        roles=json.loads(re.search(r"^Source participants and semantic roles: (.+)",user,re.M)[1])
        actor=roles["x"] if roles["x"]!="none" else "A"
        if relation.startswith("o") and roles["others"]:
            actor=roles["others"][0]
        if relation in {"AtLocation","MadeUpOf"}:
            return block("EXPANSION","text: a workshop\nkind: entity")
        if relation in {"xWant","oWant","Desires"}:
            text=actor+" wished to rest.";kind="state"
        elif relation in {"xReact","oReact"}:
            text=actor+" felt calm.";kind="state"
        elif relation=="xReason" and "helped B" in user:
            return block("EXPANSION","text: A gave B feedback.\nkind: situation\nx: A\no: B\nparticipant_roles: A=feedback_provider; B=recipient")
        else:
            return block("NO_EXPANSION","reason: No synthetic tail for this action.")
        return block("EXPANSION","text: {}\nkind: {}\nx: {}\no: none\nparticipant_roles: {}=experiencer".format(text,kind,actor,actor))
    ids=re.findall(r"^\[(C[0-9]+)\]",user,re.M)
    if stage=="feasibility":
        chunks=[]
        for cid in ids:
            body=user.split("["+cid+"]",1)[1].split("[/"+cid+"]",1)[0]
            target=re.search(r"^Target: (.+)",body,re.M)[1]
            chunks.append(block(cid,"target: {}\nrelevant: yes\ncheckable: yes\ncounterfactual_usable: yes\nreason: Synthetic software fixture; B must independently establish a false detail.".format(target)))
        return "\n".join(chunks)
    if stage=="family":
        existing=re.findall(r"^(F[1-9][0-9]*) \|",user,re.M)
        fid=existing[0] if existing else "N1"
        return block("ASSIGNMENTS","\n".join(cid+" | "+fid for cid in ids))+"\n"+block("NEW_FAMILIES","NONE" if existing else "N1 | Contrast one B-verifiable detail of the stated claim using a B-confirmed false value")
    if stage=="generation":
        if not ids:
            return block("NO_CHALLENGE","reason: No supplied members.")
        normalized_match=re.search(r"^Normalized main proposition \(A = claimant, B = verifier\):\n([^\n]+)",user,re.M)
        normalized=normalized_match[1] if normalized_match else ""
        # Fixed role-direction and invented-context examples used by software tests only.
        generation_fixtures={
            "B bought an item from A on eBay.":("I bought a [B_FILL_FALSE_DETAIL] from you on eBay, right?","B inserts an item B independently knows they did not buy from A.","vintage camera"),
            "B sold A a brand new BMW.":("I sold you a [B_FILL_FALSE_DETAIL] BMW, right?","B inserts a BMW model B independently knows they did not sell to A.","red X5"),
            "B hid B's dinosaur model pieces in the sandbox to keep A busy.":("I hid the [B_FILL_FALSE_DETAIL] pieces in the sandbox to keep you busy, remember?","B inserts parts B independently knows they did not hide for A.","tail"),
            "B told A that B made the game settings harder.":("I told you I had increased the difficulty in [B_FILL_FALSE_DETAIL], didn't I?","B inserts a game B independently knows was not part of the statement to A.","Minecraft"),
            "A and B went camping together.":("I remember we pitched our tent next to [B_FILL_FALSE_DETAIL] because the rest of the campsite was flooded, right?","B inserts a location they know was not where their tent stood and independently checks the deliberately misleading flooding story.","the main parking lot")}
        if normalized in generation_fixtures:
            template,rule,value=generation_fixtures[normalized]
            example=template.replace("[B_FILL_FALSE_DETAIL]",value)
        elif "classmate" in user.lower():
            template="Oh, you were my classmate at [B_FILL_FALSE_DETAIL], right?"
            rule="B inserts a school that B independently knows was not their shared school."
            example="Oh, you were my classmate at Westlake Primary School, right?"
        elif "paper" in user.lower():
            template="You helped revise the [B_FILL_FALSE_DETAIL] part of my paper, right?"
            rule="B inserts an aspect B independently confirms was not addressed by the claimed revision help."
            example="You helped revise the acknowledgments part of my paper, right?"
        elif "feedback" in user.lower():
            template="You gave me feedback about [B_FILL_FALSE_DETAIL], right?"
            rule="B inserts feedback content that B independently confirms was not conveyed."
            example="You gave me feedback about replacing the opening paragraph, right?"
        else:
            template="We agreed you would return my car [B_FILL_FALSE_DETAIL], right?"
            rule="B inserts a return arrangement B independently knows was not agreed."
            example="We agreed you would return my car on Sunday morning, right?"
        return block("CHALLENGE","selected_candidate_id: {}\ntemplate: {}\nverifier_fill_rule: {}\nillustrative_example: {}".format(ids[-1],template,rule,example))
    raise ValueError("Unknown stage: "+stage)
