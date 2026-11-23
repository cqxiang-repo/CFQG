import json
from cfqg.admission import hard_admission
from cfqg.entities import subtype_matches, register_mentions, detect_modality
from cfqg.graph_store import GraphStore
from cfqg.parsers import parse_expansion, parse_initialization, ParseError
from _support import Fixture


def tail(text, kind="state", x="A", o="none", subtype="unknown", mentions=None, modality="none", affected="A"):
    return f"[EXPANSION]\ntext: {text}\nkind: {kind}\nx: {x}\no: {o}\nentity_subkind: {subtype}\nentity_mentions: {json.dumps(mentions or [],ensure_ascii=False)}\nmodality: {modality}\naffected_participant: {affected}\n[/EXPANSION]"


class SemanticContracts(Fixture):
    def setUp(self):
        super().setUp()
        from cfqg.registry import Registry
        from _support import ROOT
        self.registry = Registry(ROOT / "config/atomic_registry_v1_1.json")

    def graph(self):
        g=GraphStore()
        n=g.add_node(text="A told C about camping.",kind="situation",roles={"x":"A","others":["C"]})
        return g,n

    def admit(self, relation, raw):
        g,n=self.graph()
        return hard_admission((n.id,relation),parse_expansion(raw,strict=True),g,self.registry,2)

    def test_T03_want_is_state_not_executed_event(self):
        self.assertTrue(self.admit("xWant",tail("A wanted to summit.",modality="want"))["accepted"])
        self.assertEqual(self.admit("xWant",tail("A climbed to the summit."))["rejection_reason"],"missing_relation_modality:want")
        self.assertFalse(self.admit("xWant",tail("A climbed to the summit.",kind="situation"))["accepted"])
        self.assertFalse(self.admit("xWant",tail("A climbed to the summit.",modality="want"))["accepted"])

    def test_T04_subevent_cannot_be_entity_or_later_event(self):
        self.assertEqual(self.admit("HasSubEvent",tail("tent",kind="entity",x="none",subtype="artifact",affected="none"))["rejection_reason"],"target_kind_not_allowed")
        self.assertFalse(self.admit("HasSubEvent",tail("A later returned home.",kind="situation",affected="none"))["accepted"])
        result=self.admit("HasSubEvent",tail("A set up camp.",kind="situation",affected="none"))
        self.assertTrue(result["accepted"])
        self.assertEqual(result["semantic_status"],"uncertain")
        self.assertTrue(result["semantic_unverified"])

    def test_reaction_cannot_be_communication_action(self):
        self.assertFalse(self.admit("xReact",tail("A sent C a message.",o="C"))["accepted"])

    def test_T09_third_party_is_never_B(self):
        self.assertTrue(self.admit("oReact",tail("C felt grateful.",x="C",affected="C"))["accepted"])
        self.assertFalse(self.admit("oReact",tail("B felt grateful.",x="B",affected="B"))["accepted"])
        self.assertFalse(self.admit("oReact",tail("A felt grateful for C.",o="C",affected="C"))["accepted"])

    def test_T10_open_domain_span_entities_and_subtypes(self):
        g=GraphStore(); n=g.add_node(text="A used 徒步杖 and a graphics card.",kind="situation")
        mentions=[{"text":"徒步杖","entity_subkind":"tool"},{"text":"graphics card","entity_subkind":"artifact"}]
        parsed=parse_expansion(tail(n.text,kind="situation",mentions=mentions,affected="none"),strict=True)
        register_mentions(g,n,parsed["entity_mentions"],1,self.trace())
        self.assertEqual([g.nodes[x].entity_subkind for x in ["N2","N3"]],["tool","artifact"])
        for x in ["N2","N3"]: self.assertIn((x,"ObjectUse"),self.registry.legal_actions(g,set(),2))
        for subtype in ["person","animal","natural_force"]:
            e=g.add_node(text="wind",kind="entity",entity_subkind=subtype)
            self.assertTrue(self.registry.eligible(e,self.registry.by_name["CapableOf"],2))
        self.assertTrue(subtype_matches("tool",["object"]))
        for bad in ["last Wednesday","A","red","invented drawing tablet"]:
            with self.subTest(bad=bad), self.assertRaises(ParseError):
                parse_expansion(tail(n.text,mentions=[{"text":bad,"entity_subkind":"object"}]),strict=True)

    def test_T11_abstention_is_not_a_node(self):
        parsed=parse_expansion("[NO_EXPANSION]\nreason: no intention is justified\n[/NO_EXPANSION]",strict=True)
        g,n=self.graph(); result=hard_admission((n.id,"xIntent"),parsed,g,self.registry,2)
        self.assertEqual(result["rejection_reason"],"no_tail")
        self.assertFalse(result["accepted"])
        self.assertEqual(len(g.nodes),1)

    def test_roles_passive_chinese_symmetric_and_ambiguous(self):
        for text,x,o in [("A was helped by B.","B","A"),("A被B帮助。","B","A"),("B告诉C想去登顶。","B","C"),("A and B went camping.","A","B")]:
            parsed=parse_expansion(tail(text,kind="situation",x=x,o=o,affected=x),strict=True)
            self.assertEqual(parsed["roles"],{"x":x,"others":[o]})
        for text,x,o in [("A helped B.","B","A"),("A was helped by B.","A","B"),("A inspected B's car.","A","B")]:
            with self.subTest(text=text),self.assertRaises(ParseError): parse_expansion(tail(text,x=x,o=o),strict=True)

    def test_T07_T08_attempt_and_quote_scopes_preserved(self):
        for text,mode in [("A tried to visit B.","attempt"),("A told B that C climbed a mountain.","reported"),("A想登顶。","want")]:
            self.assertIn(mode,detect_modality(text))
        self.assertNotIn("HasSubEvent",[r["name"] for r in self.registry.by_name.values() if self.registry.eligible(GraphStore().add_node(text="A wanted to summit.",kind="state",roles={"x":"A","others":[]}),r,2)])

    def test_all_relations_have_a_type_contract(self):
        self.assertEqual(len(self.registry.by_name),23)
        self.assertFalse(self.registry.warnings)
        self.assertTrue(all(len(r["allowed_target_kinds"]) < 3 for r in self.registry.by_name.values()))

    def test_T05_initialization_extracts_paper_without_role_swap(self):
        text="A helped B revise B's paper."
        raw="[NODE 1]\npredicate: help_revision\ntext: " + text + "\nkind: situation\nx: A\no: B\nentity_subkind: unknown\nentity_mentions: [{\"text\": \"B's paper\", \"entity_subkind\": \"artifact\"}]\nmodality: none\n[/NODE]"
        nodes,_=parse_initialization(raw,strict=True)
        self.assertEqual(nodes[0]["roles"],{"x":"A","others":["B"]})
        g=GraphStore();n=g.add_node(**nodes[0]);register_mentions(g,n,n.entity_mentions,0,self.trace())
        self.assertEqual(g.nodes["N2"].text,"B's paper")
        self.assertIn(("N2","ObjectUse"),self.registry.legal_actions(g,set(),2))
