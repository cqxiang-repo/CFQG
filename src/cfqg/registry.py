from .utils import digest, read_json
from .schema import ENTITY_TYPES
from .entities import participant_present, subtype_matches

EXPECTED = {"isAfter","HasSubEvent","isBefore","HinderedBy","Causes","xReason","isFilledBy","xNeed","xAttr","xEffect","xReact","xWant","xIntent","oEffect","oReact","oWant","ObjectUse","AtLocation","MadeUpOf","HasProperty","CapableOf","Desires","NotDesires"}


class Registry:
    def __init__(self,path):
        data=read_json(path)
        if not isinstance(data,dict) or set(data)!={"contract_version","relations"} or data["contract_version"]!="semantic_v3":raise ValueError("Wrong Registry contract")
        relations=data["relations"]
        if not isinstance(relations,list) or len(relations)!=23:raise ValueError("Exactly 23 relations required")
        required={"name","input_kinds","requires","allowed_target_kinds","output_mode","description","constraints"}
        for r in relations:
            if not isinstance(r,dict) or not required<=set(r) or set(r)-required-{"entity_subkinds"}:raise ValueError("Unknown/missing Registry fields")
            for key in ("name","output_mode","description","constraints"):
                if not isinstance(r[key],str) or not r[key].strip() or not r[key].isascii():raise ValueError("Registry text must be English/ASCII")
            for key,allowed in (("input_kinds",{"situation","state","entity"}),("allowed_target_kinds",{"situation","state","entity"}),("requires",{"x","other","explicit_blank"})):
                values=r[key]
                if not isinstance(values,list) or not all(isinstance(v,str) and v in allowed for v in values) or len(set(values))!=len(values) or (key!="requires" and not values):raise ValueError("Invalid Registry type list")
            if "entity_subkinds" in r and (not isinstance(r["entity_subkinds"],list) or not r["entity_subkinds"] or not all(isinstance(t,str) and t in ENTITY_TYPES for t in r["entity_subkinds"])):raise ValueError("Invalid subtype restriction")
        self.by_name={r["name"]:r for r in relations}
        if set(self.by_name)!=EXPECTED or len(self.by_name)!=23:raise ValueError("Registry relation set changed")
        if sum(r["output_mode"]=="proposition" for r in relations)!=22 or self.by_name["isFilledBy"]["output_mode"]!="filler_only":raise ValueError("isFilledBy must remain filler-only")
        self.data=data;self.contract_version=data["contract_version"];self.hash=digest(data)

    def eligible(self,node,relation,max_depth):
        if node.atomic_depth>=max_depth or relation["output_mode"]!="proposition" or node.kind not in relation["input_kinds"]:return False
        for role in relation["requires"]:
            if role=="explicit_blank":return False
            if role=="x" and not participant_present(node.text,node.roles.get("x","none")):return False
            if role=="other" and (not node.roles.get("others") or not all(participant_present(node.text,p) for p in node.roles["others"])):return False
        subtypes=relation.get("entity_subkinds")
        return not subtypes or subtype_matches(node.entity_type,subtypes)

    def legal_actions(self,graph,attempted,max_depth,max_attempts=1):
        def remaining(action):
            count=attempted.get(action,0) if isinstance(attempted,dict) else int(action in attempted)
            return count<max_attempts
        return sorted((n.id,r["name"]) for n in graph.nodes.values() for r in self.by_name.values()
                      if remaining((n.id,r["name"])) and self.eligible(n,r,max_depth))

    def target_kinds(self,name):return self.by_name[name]["allowed_target_kinds"]
