import re
from .utils import normalize


def check_challenge(premise, question, target):
    p,q = normalize(premise).rstrip(".。"), normalize(question)
    contained = p in q
    # Strong lexical contradictions only. Paraphrase and cross-language outputs need review.
    tokens = lambda s: set(re.findall(r"[a-z]{4,}",normalize(s))) - {"that","this","with","from","about","during","detail","selected","claim","target","aspect"}
    pt,qt,tt = tokens(premise),tokens(question),tokens(target)
    alignment = False if pt and tt and not pt & tt and not qt & tt and not re.search(r"[\u4e00-\u9fff]",premise+question+target) else None
    multiple = bool(re.search(r"[;；]|\band (?:also|then)\b|而且|并且还",premise,re.I))
    return {"premise_in_question_pass": True if contained else None,
            "target_alignment_pass":alignment,
            "single_false_premise_pass":False if multiple else None,
            "verified_false_in_scenario":None,
            "semantic_quality_status":"failed" if alignment is False or multiple else "unverified"}
