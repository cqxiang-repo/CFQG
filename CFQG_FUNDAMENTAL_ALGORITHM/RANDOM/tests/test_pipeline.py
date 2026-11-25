import ast
import contextlib
import copy
import io
import json
from pathlib import Path
import random
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
from cfqg.config import load_config,validate,validate_assets,ConfigError
from cfqg.schema import Node,FrameDefinition,FrameElement,OpenSlotSpec,Candidate,EntityMention,FeasibilityResult,ChallengeFamily,Challenge,plain,PROTOCOL_VERSION,CONTRACT_REVISION
from cfqg.dataset import load_claims
from cfqg.graph_store import GraphStore
from cfqg.parsers import parse_initialization,parse_decomposition,parse_expansion,parse_feasibility,parse_family_batch,parse_challenge,ParseError,repair_terminal_entities_close
from cfqg.entities import register_mentions
from cfqg.registry import Registry
from cfqg.prompts import PromptLibrary
from cfqg.logging import TraceRecorder
from cfqg.llm_client import LLMClient,LLMError
from cfqg.pipeline import run_claim,postprocess
from cfqg.feasibility import evaluate_in_batches,cache_key,validate_saved_result
from cfqg.families import incremental_cluster
from cfqg.generate import generate_families
from cfqg.candidate_pool import exact_evaluation_pool
from cfqg.target_context import compact_candidate_context
from cfqg.admission import hard_admission
from cfqg.mock import mock_response
from cfqg.replay import replay_prefix,reconstruct
from cfqg.recover import recover_postprocess
from cfqg.cli import main,parser
from cfqg.utils import read_json,write_json,digest


def lines(path):
    return [json.loads(x) for x in Path(path).read_text(encoding="utf-8").splitlines() if x.strip()]


def init(text="A helped B revise B's paper.",objective="veracity",x="A",o="B",semantic="A=helper; B=beneficiary",kind="situation"):
    return "[OBJECTIVE]\ntype: {}\n[/OBJECTIVE]\n[NODE 1]\npredicate: experience\ntext: {}\nkind: {}\nx: {}\no: {}\nparticipant_roles: {}\n[/NODE]".format(objective,text,kind,x,o,semantic)


def expansion(text="A wished to rest.",kind="state",x="A",o="none",semantic="A=experiencer"):
    return "[EXPANSION]\ntext: {}\nkind: {}\nx: {}\no: {}\nparticipant_roles: {}\n[/EXPANSION]".format(text,kind,x,o,semantic)


def decomp(text):
    return mock_response("decomposition","Target node: "+text,"1")


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix="cfqg-tests-");self.root=Path(self.temp.name)
        self.assertTrue(self.root.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve()))
        self.addCleanup(self.temp.cleanup)
        self.cfg=copy.deepcopy(load_config(ROOT/"config.example.json"))
        self.cfg["feasibility"]["cache_path"]=str(self.root/"cache")
        self.cfg["feasibility"]["use_cache"]=False
        self.cfg["model"]=dict.fromkeys(self.cfg["model"],"unit-model")
        self.cfg["api"]["api_key"]="unit-secret-never-publish"
        self.cfg["api"]["api_key_env"]="CFQG_UNIT_KEY_UNUSED"
        self.cfg["api"]["base_url_env"]="CFQG_UNIT_URL_UNUSED"
        self.cfg["logging"]["console_progress"]=False
        self.registry=Registry(ROOT/"config/atomic_registry.json");self.prompts=PromptLibrary(ROOT/"prompts")
        self.record={"claim_id":"REVISION","claim":"I helped you revise your paper."}

    def trace(self,name="trace",objective="veracity"):
        trace=TraceRecorder(self.root/name,self.record,self.cfg,42,self.registry,self.prompts,True)
        if objective:trace.set_prediction(objective)
        return trace

    def run_mock(self,name="run",record=None):
        return run_claim(record or self.record,self.cfg,self.root/name,42,True)

    def candidates(self,n=2):
        return [Candidate("C{}".format(i),"S{}".format(i),"N1","F1","assisted_activity",
            "revision aspect {}".format(i),"B's paper","anchored_refinement",
            [{"node_id":"N1","text":"A helped B revise B's paper.","relation":None}],"asserted",0,
            ["C{}".format(i)],["S{}".format(i)]) for i in range(1,n+1)]

    def evaluations(self,candidates):
        return [FeasibilityResult(c.id,c.target,True,True,True,"Synthetic fixture.") for c in candidates]

    def test_01_claim_only_input_cli_and_config(self):
        for suffix,body in [(".jsonl",json.dumps(self.record)+"\n"),(".txt",self.record["claim"]+"\n")]:
            path=self.root/("input"+suffix);path.write_text(body,encoding="utf-8")
            record=load_claims(path)[0]
            self.assertEqual(set(record),{"claim_id","claim"});self.assertEqual(record["claim"],self.record["claim"])
        for key in ("verification_context","gold_verification_objective","annotations","verification_objective","extra"):
            path=self.root/"bad.json";write_json(path,[{**self.record,key:"private"}])
            with self.assertRaises(ValueError):load_claims(path)
        with contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):parser().parse_args(["--objective","identity"])
        self.assertEqual(parser().parse_args([]).config,"config.json")
        for section,key,value in [("generation","target_k",3),("feasibility","max_batch_retries",2),("candidates","include_filled_anchors",True)]:
            bad=copy.deepcopy(self.cfg);bad[section][key]=value
            with self.assertRaises(ConfigError):validate(bad)

        atomic=load_claims(ROOT/"data/claims_atomic_pilot20.jsonl")
        originals=load_claims(ROOT/"results/pilot_20/selected_claims.jsonl")
        self.assertEqual(len(atomic),20);self.assertEqual([r["claim_id"] for r in atomic],[r["claim_id"] for r in originals])
        self.assertEqual(atomic[0]["claim"],"We climbed a mountain together.")
        self.assertNotIn("echo",atomic[0]["claim"])
        self.assertTrue(all(set(r)=={"claim_id","claim"} for r in atomic))
        self.assertEqual(atomic[-1]["claim"],"You told me you made the game settings harder.")
        self.assertIn("because the nurses",atomic[12]["claim"])
        def atomic_fixture(stage,user,cid):
            if stage=="decomposition":
                return "[FRAMES]\nF1 | climbing | climbed | Climbing activity\n[/FRAMES]\n[FRAME_ELEMENTS]\nF1 | mountain | a mountain | Mountain climbed\n[/FRAME_ELEMENTS]\n[OPEN_SLOTS]\nF1.mountain | anchored_refinement | specific mountain identity | a mountain\n[/OPEN_SLOTS]\n[ENTITIES]\nNONE\n[/ENTITIES]"
            if stage=="expansion":return "[NO_EXPANSION]\nreason: No fixture tail.\n[/NO_EXPANSION]"
            return mock_response(stage,user,cid)
        with patch("cfqg.mock.mock_response",side_effect=atomic_fixture):result=self.run_mock("atomic",atomic[0])
        self.assertEqual(result["status"],"success")
        calls=[read_json(p) for p in (self.root/"atomic/calls").glob('*.json')]
        generation=next(c for c in calls if c["stage"]=="generation")
        self.assertIn("We climbed a mountain together.",generation["user_prompt"])
        self.assertIn("A and B climbed a mountain together.",generation["user_prompt"])
        self.assertNotIn("echo",generation["user_prompt"])

    def test_02_single_root_roles_scope_and_rejected_legacy(self):
        fixtures=[("A helped B revise B's paper.","A","B","A=helper; B=beneficiary"),
            ("A did not camp.","A","none","A=actor"),
            ("A tried to visit B.","A","B","A=visitor; B=host"),
            ("A told B that C climbed a mountain.","A","B","A=speaker; B=listener; C=climber"),
            ("A was helped by B.","B","A","A=beneficiary; B=helper"),
            ("A revised B's paper.","A","none","A=editor; B=document_owner")]
        for text,x,o,semantic in fixtures:
            result=parse_initialization(init(text,x=x,o=o,semantic=semantic))
            self.assertEqual(len(result.nodes),1);self.assertEqual(result.nodes[0]["text"],text)
            self.assertNotIn("relations",plain(result))
            self.assertEqual(result.nodes[0]["roles"]["others"],[] if o=="none" else [o])
        owner=parse_initialization(init("A revised B's paper.",o="none",semantic="A=editor; B=document_owner")).nodes[0]
        owner_node=Node("N1",**owner)
        self.assertFalse(self.registry.eligible(owner_node,self.registry.by_name["oEffect"],2))
        raw=init()
        for bad in [raw+"\n[RELATIONS]\nNONE\n[/RELATIONS]",raw+"\n"+raw.split("[NODE 1]")[1].join(["[NODE 2]", ""]),
            raw.replace("type: veracity","type: ambiguous"),raw.replace("x: A","x: C"),
            raw.replace("o: B","o: A"),raw.replace("B=beneficiary","C=beneficiary"),raw.replace("participant_roles:","entity_type:")]:
            with self.assertRaises(ParseError):parse_initialization(bad)
        # No active/passive or lexical role-direction judge in a structural parser.
        reversed_roles=parse_initialization(init(x="B",o="A",semantic="A=beneficiary; B=helper"))
        self.assertEqual(reversed_roles.nodes[0]["roles"]["x"],"B")

        basketball=mock_response("initialization","Claim:\nI returned your lost basketball to you.","L1")
        result=parse_initialization(basketball)
        self.assertEqual(result.nodes[0]["roles"]["semantic_roles"]["B"],"owner_and_recipient")
        with self.assertRaises(ParseError):
            parse_initialization(basketball.replace("B=owner_and_recipient","B=owner; B=recipient"))

    def test_03_binary_prediction_full_claim_flow_and_error(self):
        for name,claim,objective in [("class","I was your classmate.","identity"),("help",self.record["claim"],"veracity"),("repair","I repaired your car.","veracity")]:
            result=self.run_mock(name,{"claim_id":name,"claim":claim})
            self.assertEqual(result["predicted_objective"],objective)
            self.assertEqual(result["objective_source"],"llm_initialization")
            self.assertEqual(result["totals"]["calls_by_stage"]["expansion"],12)
            call=read_json(self.root/name/"calls/L00001.json")
            self.assertEqual(call["user_prompt"],"Claim:\n"+claim)
            for key in ("gold_objective","verification_context","annotations"):self.assertNotIn(key,result)
        self.assertEqual(self.run_mock("bad",{"claim_id":"BAD","claim":"???"})["status"],"initialization_error")

    def test_04_frames_slots_and_explicit_school_feedback_distinctions(self):
        text="A helped B revise B's paper.";raw=decomp(text)
        frames,elements,specs,mentions=parse_decomposition(raw,text)
        self.assertEqual(len(frames),2);self.assertEqual(len(specs),2)
        self.assertTrue(all(s.origin=="anchored_refinement" for s in specs))
        self.assertNotIn("feedback_content",raw)
        feedback=parse_decomposition(decomp("A gave B feedback."),"A gave B feedback.")
        self.assertEqual(feedback[2][0].origin,"unexpressed_element")
        for school,count in [("elementary school",1),("Experimental Primary School",0)]:
            statement="A and B were classmates in "+school+"."
            self.assertEqual(len(parse_decomposition(decomp(statement),statement)[2]),count)
        none="\n".join("[{}]\nNONE\n[/{}]".format(tag,tag) for tag in ("FRAMES","FRAME_ELEMENTS","OPEN_SLOTS","ENTITIES"))
        self.assertEqual(parse_decomposition(none,"A met B."),([],[],[],[]))
        for bad in [raw.replace("F2 | document |","F9 | document |"),raw.replace("F2.document |","F2.unknown |"),
            raw.replace("anchored_refinement","unexpressed_element"),raw.replace("| helped |","| imagined |"),
            raw.replace("F1 | helper | A |","F1 | helper | A | extra |")]:
            with self.assertRaises(ParseError):parse_decomposition(bad,text)

        # One narrowly scoped mechanical repair, always followed by the strict parser.
        self.assertEqual(repair_terminal_entities_close(raw),(raw,False))
        missing=raw.rsplit("\n[/ENTITIES]",1)[0]
        fixed,attempted=repair_terminal_entities_close(missing)
        self.assertTrue(attempted);self.assertEqual(fixed,missing+"\n[/ENTITIES]")
        self.assertEqual(parse_decomposition(fixed,text),parse_decomposition(raw,text))
        for broken in (missing.replace("[/FRAMES]",""),missing+"\n[ENTITIES]",raw+"\nTrailing commentary",missing+"\n[EXTRA]\nx\n[/EXTRA]"):
            self.assertEqual(repair_terminal_entities_close(broken),(broken,False))
        for broken in (missing.replace("| helped |","| imagined |"),missing.rsplit("B's paper",1)[0]+"B"):
            fixed,attempted=repair_terminal_entities_close(broken)
            self.assertTrue(attempted)
            with self.assertRaises(ParseError):parse_decomposition(fixed,text)
        # Run the actual decompose caller to audit accepted and rejected repairs with one API call per node.
        from cfqg.decompose import decompose_node
        from cfqg.metrics import decomposition_metrics
        samples=[(missing,True),(missing.replace("| helped |","| imagined |"),False),(missing.rsplit("B's paper",1)[0]+"B",False),(raw,True)]
        for index,(body,accepted) in enumerate(samples):
            graph=GraphStore();node=graph.add_node(**parse_initialization(init()).nodes[0]);graph.initial_roots=[node.id]
            trace=self.trace("repair"+str(index));client=LLMClient(self.cfg,trace,True)
            with patch("cfqg.mock.mock_response",return_value=body):
                decompose_node(self.record["claim"],node,graph,client,self.prompts,trace,self.cfg,0)
            self.assertEqual(trace.totals["calls"],1)
            self.assertEqual(node.decomposition_status,"completed" if accepted else "failed")
            self.assertEqual(read_json(trace.directory/"calls/L00001.json")["response_text"],body)
            audit=[e for e in lines(trace.directory/"events.jsonl") if e["event_type"]=="decomposition_format_repair"]
            self.assertEqual(len(audit),int(index<3))
            metrics=decomposition_metrics(graph)
            self.assertEqual(metrics["format_repair_attempted_count"],int(index<3))
            self.assertEqual(metrics["format_repair_accepted_count"],int(index==0))
            self.assertEqual(metrics["format_repair_rejected_count"],int(index in (1,2)))
            self.assertEqual(metrics["decomposition_failed_count"],int(not accepted))
            self.assertEqual(trace.totals["parser_failed_calls"],int(not accepted))
            if audit:self.assertEqual(audit[0]["accepted_by_parser"],accepted)

    def test_05_assets_registry_schema_grammar_and_entity_open_domain(self):
        validate_assets(self.cfg,self.registry,self.prompts)
        self.assertEqual(len(self.registry.by_name),23)
        self.assertEqual(sum(r["output_mode"]=="proposition" for r in self.registry.by_name.values()),22)
        for cls in (Node,Candidate,Challenge,ChallengeFamily,FeasibilityResult):
            for old in ("entity_type","affected_participant","representative_candidate_id","conditions","false_premise","question","tested_relation"):
                self.assertNotIn(old,cls.__dataclass_fields__)
        graph=GraphStore();text="A used a quux resonator beside B's paper."
        parent=graph.add_node(text=text,kind="situation",epistemic_status="hypothetical");graph.initial_roots=[parent.id]
        mentions=[EntityMention("a quux resonator"),EntityMention("B's paper")]
        trace=self.trace();register_mentions(graph,parent,mentions,0,trace);register_mentions(graph,parent,mentions,0,trace)
        self.assertEqual(len(graph.nodes),3)
        self.assertTrue(all(n.epistemic_status=="hypothetical" for n in graph.nodes.values()))
        self.assertIn(("N2","ObjectUse"),self.registry.legal_actions(graph,{},2))
        self.assertNotIn(("N2","isFilledBy"),self.registry.legal_actions(graph,{},2))
        self.assertTrue(all(n.decomposition_status=="not_applicable" for n in list(graph.nodes.values())[1:]))
        for templates in self.prompts.templates.values():
            for text in templates.values():
                self.assertNotIn(PROTOCOL_VERSION,text);self.assertNotIn(CONTRACT_REVISION,text)
        for path in list((ROOT/"src").rglob("*.py"))+list((ROOT/"scripts").glob("*.py"))+list((ROOT/"tests").glob("*.py")):
            ast.parse(path.read_text(encoding="utf-8-sig"),filename=str(path),feature_version=(3,10))

    def test_06_expansion_structural_admission_without_semantic_keywords(self):
        graph=GraphStore();node=graph.add_node(**parse_initialization(init()).nodes[0])
        for relation,text in [("xWant","A yearned for quiet."),("xReason","The revision was difficult."),("oReact","B sent a note.")]:
            x="B" if text.startswith("B ") else "A" if text.startswith("A ") else "none"
            parsed=parse_expansion(expansion(text,x=x,semantic=x+"=participant" if x!="none" else "none"))
            result=hard_admission((node.id,relation),parsed,graph,self.registry,2)
            self.assertTrue(result["accepted"]);self.assertEqual(result["semantic_status"],"uncertain")
        tail=parse_expansion("[EXPANSION]\ntext: a quux resonator\nkind: entity\n[/EXPANSION]")
        self.assertFalse(hard_admission((node.id,"HasSubEvent"),tail,graph,self.registry,2)["accepted"])
        self.assertFalse(hard_admission((node.id,"xWant"),parse_expansion(expansion(node.text,kind="situation",o="B",semantic="A=helper; B=beneficiary")),graph,self.registry,2)["accepted"])
        for bad in [expansion()+"\nextra",expansion().replace("participant_roles:","affected_participant:"),"[EXPANSION]\ntext: car\nkind: entity\nentity_type: artifact\n[/EXPANSION]"]:
            with self.assertRaises(ParseError):parse_expansion(bad)

        correct=expansion("B felt a sense of camaraderie.",x="B",semantic="B=experiencer")
        self.assertEqual(parse_expansion(correct)["roles"]["others"],[])
        with self.assertRaises(ParseError):parse_expansion(correct.replace("o: none","o: A"))
        nurses=expansion("the nurses dislike discomfort.",x="none",semantic="none")
        self.assertEqual(parse_expansion(nurses)["roles"]["x"],"none")
        with self.assertRaises(ParseError):parse_expansion(nurses.replace("x: none","x: the nurses"))

    def test_07_random_budgets_failure_cost_and_seed(self):
        a=self.run_mock("a");b=self.run_mock("b")
        def actions(name):return [e["selected_action"] for e in lines(self.root/name/"events.jsonl") if e["event_type"]=="action_selected"]
        self.assertEqual(actions("a"),actions("b"));self.assertEqual(a["atomic_attempts"],12)
        self.assertLessEqual(a["totals"]["calls_by_stage"]["decomposition"],16)
        counter=0
        def bad(stage,user,cid):
            nonlocal counter
            if stage=="expansion":
                counter+=1
                if counter%3==0:raise OSError("synthetic transport error")
                return "[NO_EXPANSION]\nreason: no tail\n[/NO_EXPANSION]" if counter%3==1 else "bad format"
            return mock_response(stage,user,cid)
        with patch("cfqg.mock.mock_response",side_effect=bad):failed=self.run_mock("fail")
        self.assertEqual(failed["atomic_attempts"],12);self.assertEqual(failed["no_tail"],4);self.assertEqual(failed["atomic_failed"],8)
        state=reconstruct(self.root/"a",12)
        self.assertTrue(all(n["atomic_depth"]<=2 for n in state["graph"]["nodes"]))
        self.assertTrue(all(not e["selected_action"][0].startswith("S") for e in lines(self.root/"a/events.jsonl") if e["event_type"]=="action_selected"))

        # Frozen action sequence from the retained pre-change software Mock run (not a model-quality test).
        golden=[["N1","oWant"],["N2","MadeUpOf"],["N4","ObjectUse"],["N4","NotDesires"],["N1","Causes"],["N3","Causes"],["N4","AtLocation"],["N1","isBefore"],["N4","HasProperty"],["N1","xReact"],["N1","HinderedBy"],["N5","Causes"]]
        random_cfg=copy.deepcopy(self.cfg)
        random_cfg["search"].update(policy="random",action_sampling="uniform_over_legal_actions")
        result=run_claim(self.record,random_cfg,self.root/"golden",12822319252587059448,True)
        history=reconstruct(self.root/"golden",12)["action_history"]
        self.assertEqual([h["action"] for h in history],golden)
        self.assertEqual(result["atomic_attempts"],12)

    def test_08_slot_only_pool_full_path_dedup_and_epistemic_source(self):
        graph=GraphStore();root=graph.add_node(text="A gave B feedback.",kind="situation");graph.initial_roots=[root.id]
        frames,elements,specs,mentions=parse_decomposition(decomp(root.text),root.text)
        graph.decompositions[root.id]={"frames":frames,"frame_elements":elements}
        self.assertEqual(graph.candidates(self.cfg["candidates"]),[])
        graph.add_slots(root,specs+specs,0)
        for relation in ("xReason","xEffect"):
            child=graph.add_node(text=root.text,kind="situation",atomic_depth=1)
            graph.add_edge(root.id,child.id,relation,"atomic",1);graph.add_slots(child,specs,1)
        raw=graph.candidates(self.cfg["candidates"]);unique=exact_evaluation_pool(raw)
        self.assertEqual(len(raw),4);self.assertEqual(len(unique),3)
        self.assertEqual(unique[0].source_slot_ids,["S1","S2"])
        self.assertEqual(unique[1].epistemic_status,"hypothetical")
        self.assertEqual(len(unique[1].discovery_path),2)
        self.assertIn("Semantic anchor: F1.feedback_content",compact_candidate_context(unique[1]))
        self.assertEqual(plain(GraphStore.from_snapshot(plain(graph.snapshot())).candidates(self.cfg["candidates"])),plain(raw))

    def test_09_five_field_feasibility_cache_and_strict_saved_schema(self):
        raw=mock_response("feasibility","[C1]\nTarget: shared school identity\n[/C1]","L1")
        parsed=parse_feasibility(raw,["C1"])[0];self.assertTrue(parsed.potentially_checkable)
        self.assertEqual(validate_saved_result(plain(parsed)),parsed)
        self.assertFalse(parse_feasibility(raw.replace("checkable: yes","checkable: no"),["C1"])[0].potentially_checkable)
        for bad in [raw.replace("relevant: yes","relevant: true"),raw.replace("reason:","conditions: []\nreason:"),raw+"\n"+raw]:
            with self.assertRaises(ParseError):parse_feasibility(bad,["C1"])
        with self.assertRaises(ValueError):validate_saved_result({**plain(parsed),"conditions":[]})
        self.cfg["feasibility"]["use_cache"]=True
        cs=self.candidates(1);trace=self.trace();client=LLMClient(self.cfg,trace,True)
        evaluate_in_batches("claim",cs,"veracity",self.cfg,client,self.prompts,trace)
        evaluate_in_batches("claim",cs,"veracity",self.cfg,client,self.prompts,trace)
        self.assertEqual(trace.totals["calls"],1)
        key=cache_key("claim","veracity",cs[0],self.cfg,client,self.prompts)
        self.assertNotEqual(key,cache_key("claim","identity",cs[0],self.cfg,client,self.prompts))
        path=Path(self.cfg["feasibility"]["cache_path"])/(key+".json")
        cached=read_json(path);cached["contract_revision"]="minimal_prompt_v3";write_json(path,cached)
        evaluate_in_batches("claim",cs,"veracity",self.cfg,client,self.prompts,trace)
        self.assertEqual(trace.totals["calls"],2)

        old_prompts=copy.deepcopy(self.prompts)
        old_prompts.versions["feasibility"]=read_json(ROOT/"docs/prompt_digest_changes.json")["stages"]["feasibility"]["before"]
        self.assertNotEqual(key,cache_key("claim","veracity",cs[0],self.cfg,client,old_prompts))
        # Fixed independent response fixtures exercise the labels, not real semantic prediction quality.
        targets=["possible flooding at the campsite","identity of the cricket match","pattern of shoes B failed to notice","A's private mental state"]
        fixtures=self.candidates(4)
        for c,target in zip(fixtures,targets):c.target=target
        fixtures[0].epistemic_status="hypothetical"
        body="\n".join("[{}]\ntarget: {}\nrelevant: yes\ncheckable: {}\ncounterfactual_usable: {}\nreason: {}\n[/{}]".format(c.id,c.target,"yes" if index<2 else "no","yes" if index<2 else "no",
            "B can independently confirm a false contrast; the model need not know the true value." if index<2 else "B has no independent knowledge of this private or unnoticed fact.",c.id) for index,c in enumerate(fixtures))
        fixture_trace=self.trace("feasibility_examples")
        with patch("cfqg.mock.mock_response",return_value=body):
            evaluated=evaluate_in_batches("Atomic claim",fixtures,"veracity",self.cfg,LLMClient(self.cfg,fixture_trace,True),self.prompts,fixture_trace)
        self.assertEqual([e.potentially_checkable for e in evaluated],[True,True,False,False])

    def test_10_feasibility_bounded_retry_split_partial_and_singleton(self):
        cs=self.candidates(11);trace=self.trace();sent=[]
        def failures(stage,user,cid):
            ids=__import__('re').findall(r"^\[(C[0-9]+)\]",user,__import__('re').M);sent.append(ids)
            if len(sent)<=2:return "malformed"
            if len(sent)==3:raise OSError("split network error")
            return mock_response(stage,user,cid)
        with patch("cfqg.mock.mock_response",side_effect=failures):
            results=evaluate_in_batches("claim",cs,"veracity",self.cfg,LLMClient(self.cfg,trace,True),self.prompts,trace)
        self.assertEqual([len(x) for x in sent],[10,10,5,5,1])
        self.assertEqual([e.candidate_id for e in results],["C6","C7","C8","C9","C10","C11"])
        self.assertEqual(trace.manifest["feasibility_failed_ids"],["C1","C2","C3","C4","C5"])
        self.assertEqual(len(lines(trace.directory/"feasibility_errors.jsonl")),3)
        self.assertEqual(trace.totals["calls"],5)
        single=self.trace("single")
        with patch("cfqg.mock.mock_response",return_value="bad"):
            self.assertEqual(evaluate_in_batches("claim",cs[:1],"veracity",self.cfg,LLMClient(self.cfg,single,True),self.prompts,single),[])
        self.assertEqual(single.totals["calls"],2)

    def test_11_incremental_family_cross_batch_partition_and_context_limit(self):
        cs=self.candidates(23);trace=self.trace()
        families=incremental_cluster("claim",cs,self.evaluations(cs),"veracity",self.cfg,LLMClient(self.cfg,trace,True),self.prompts,trace)
        self.assertEqual(len(families),1);self.assertEqual(families[0].members,[c.id for c in cs]);self.assertEqual(trace.totals["calls"],3)
        events=[e for e in lines(trace.directory/"events.jsonl") if e["event_type"]=="family_batch_completed"]
        self.assertEqual([len(e["candidate_ids"]) for e in events],[10,10,3]);self.assertEqual(events[1]["reused_family_count"],1)
        raw="[ASSIGNMENTS]\nC1 | N2\nC2 | N1\n[/ASSIGNMENTS]\n[NEW_FAMILIES]\nN1 | mechanism one\nN2 | mechanism two\n[/NEW_FAMILIES]"
        self.assertEqual(parse_family_batch(raw,["C1","C2"],set())[0][0],["C1","N2"])
        mapping_trace=self.trace("mapping")
        with patch("cfqg.mock.mock_response",return_value=raw):
            mapped=incremental_cluster("claim",cs[:2],self.evaluations(cs[:2]),"veracity",self.cfg,LLMClient(self.cfg,mapping_trace,True),self.prompts,mapping_trace)
        self.assertEqual([(f.id,f.description,f.members) for f in mapped],[("F1","mechanism two",["C1"]),("F2","mechanism one",["C2"])])
        for bad in [raw.replace("C2 | N1","C1 | N1"),raw.replace("C2 | N1","C2 | F8"),raw.replace("C2 | N1","C2 | N2"),raw.replace("mechanism one","")]:
            with self.assertRaises(ParseError):parse_family_batch(bad,["C1","C2"],set())
        small=copy.deepcopy(self.cfg);small["family"]["max_input_characters"]=1
        limited=self.trace("limit")
        with self.assertRaisesRegex(ValueError,"single candidate"):
            incremental_cluster("claim",cs,self.evaluations(cs),"veracity",small,LLMClient(small,limited,True),self.prompts,limited)
        self.assertEqual(limited.totals["calls"],0)
        # Deterministic size halving preserves full existing-family context.
        from cfqg.target_context import compact_candidate_context
        existing="NONE"
        sys_prompt,user=self.prompts.render("family",original_claim="claim",verification_objective="veracity",existing_family_blocks=existing,
            candidate_blocks="\n".join("[{}]\n{}\n[/{}]".format(c.id,compact_candidate_context(c),c.id) for c in cs[:2]))
        small["family"]["max_input_characters"]=len(sys_prompt)+len(user)+200
        half=self.trace("halved")
        result=incremental_cluster("claim",cs[:4],self.evaluations(cs[:4]),"veracity",small,LLMClient(small,half,True),self.prompts,half)
        self.assertEqual(result[0].members,[c.id for c in cs[:4]])
        self.assertTrue(any(e["event_type"]=="family_context_halved" for e in lines(half.directory/"events.jsonl")))

        # Explicit multi-batch mechanism assignments; source paths do not force separate families.
        cs=self.candidates(5)
        for c,target in zip(cs,["stand location","BMW down-payment amount","stand location","BMW model","BMW down-payment amount"]):c.target=target
        cs[2].epistemic_status="hypothetical";cs[2].source_node_id="N2";cs[2].discovery_path.append({"node_id":"N2","text":"A sold lemonade at the stand.","relation":"xEffect"})
        cfg=copy.deepcopy(self.cfg);cfg["family"]["batch_size"]=2
        responses=["[ASSIGNMENTS]\nC1 | N1\nC2 | N2\n[/ASSIGNMENTS]\n[NEW_FAMILIES]\nN1 | Contrast the stand location\nN2 | Contrast the BMW down-payment amount\n[/NEW_FAMILIES]",
            "[ASSIGNMENTS]\nC3 | F1\nC4 | N1\n[/ASSIGNMENTS]\n[NEW_FAMILIES]\nN1 | Contrast the BMW model\n[/NEW_FAMILIES]",
            "[ASSIGNMENTS]\nC5 | F2\n[/ASSIGNMENTS]\n[NEW_FAMILIES]\nNONE\n[/NEW_FAMILIES]"]
        trace=self.trace("mechanisms")
        with patch("cfqg.mock.mock_response",side_effect=responses):
            result=incremental_cluster("Atomic claim",cs,self.evaluations(cs),"veracity",cfg,LLMClient(cfg,trace,True),self.prompts,trace)
        self.assertEqual([f.members for f in result],[["C1","C3"],["C2","C5"],["C4"]])
        self.assertIn("F1 | Contrast the stand location",read_json(trace.directory/"calls/L00002.json")["user_prompt"])

    def test_12_generation_all_members_once_template_and_strict_selection(self):
        for count in (0,1,2,10):
            trace=self.trace("g"+str(count));cs=self.candidates(max(count,3));ev=self.evaluations(cs)
            families=[ChallengeFamily("F"+str(i+1),"Contrast a B-verifiable revision aspect.",[c.id]) for i,c in enumerate(cs[:count])]
            if count==1:families[0].members=[c.id for c in cs]
            sent=0
            def response(stage,user,cid):
                nonlocal sent
                sent+=1
                if count==10 and sent==9:return "[NO_CHALLENGE]\nreason: Cannot construct a usable template.\n[/NO_CHALLENGE]"
                if count==10 and sent==10:raise OSError("synthetic API failure")
                return mock_response(stage,user,cid)
            with patch("cfqg.mock.mock_response",side_effect=response):
                outputs=generate_families("X","paper claim",cs,ev,families,"veracity",self.cfg,LLMClient(self.cfg,trace,True),self.prompts,trace,normalized_main_claim="A helped B revise B's paper.")
            self.assertEqual(len(outputs),count);self.assertEqual(trace.totals["calls"],count)
            if count==1:
                self.assertEqual(outputs[0].selected_candidate_id,"C3")
                user=read_json(trace.directory/"calls/L00001.json")["user_prompt"]
                for c in cs:self.assertIn("["+c.id+"]",user)
            if count==10:self.assertEqual([sum(o.generation_status==s for o in outputs) for s in ("success","abstained","failed")],[8,1,1])
        raw=mock_response("generation","[C1]\npaper","L1")
        self.assertEqual(parse_challenge(raw,["C1"])["template"].count("[B_FILL_FALSE_DETAIL]"),1)
        for bad in [raw.replace("selected_candidate_id: C1","selected_candidate_id: C9"),raw.replace("[B_FILL_FALSE_DETAIL]","[WRONG]"),
            raw.replace("illustrative_example:","illustrative_example: [B_FILL_FALSE_DETAIL]"),raw.replace("template:","template: [B_FILL_FALSE_DETAIL]")]:
            with self.assertRaises(ParseError):parse_challenge(bad,["C1"])

        consistent="[CHALLENGE]\nselected_candidate_id: C1\ntemplate: You revised the [B_FILL_FALSE_DETAIL] section, right?\nverifier_fill_rule: B inserts a section B knows was not revised.\nillustrative_example: You revised the introduction section, right?\n[/CHALLENGE]"
        self.assertEqual(parse_challenge(consistent,["C1"])["generation_status"],"success")
        for bad in [consistent.replace("You revised the introduction section, right?","We discussed the introduction yesterday."),
            consistent.replace("introduction section"," section"),
            consistent.replace("[B_FILL_FALSE_DETAIL]","[B_FILL_FALSE_DETAIL] {UNKNOWN}"),
            consistent.replace("[B_FILL_FALSE_DETAIL]","[B_FILL_FALSE_DETAIL] <UNKNOWN>"),
            consistent.replace("[B_FILL_FALSE_DETAIL]","[B_FILL_FALSE_DETAIL] [OTHER]"),
            consistent.replace("[B_FILL_FALSE_DETAIL]","[B_FILL_FALSE_DETAIL] [B_FILL_FALSE_DETAIL]"),
            consistent.replace("introduction section","{UNKNOWN} section"),
            consistent.replace("introduction section","<UNKNOWN> section"),
            consistent.replace("introduction section","[B_FILL_FALSE_DETAIL] section")]:
            with self.assertRaises(ParseError):parse_challenge(bad,["C1"])

        cases=[("You bought an item from me on eBay.","B bought an item from A on eBay.","I bought a "),
            ("You sold me a brand new BMW.","B sold A a brand new BMW.","I sold you a "),
            ("You hid your dinosaur model pieces in the sandbox to keep me busy.","B hid B's dinosaur model pieces in the sandbox to keep A busy.","I hid the "),
            ("You told me you made the game settings harder.","B told A that B made the game settings harder.","I told you "),
            ("We went camping together.","A and B went camping together.","I remember we pitched ")]
        for index,(original,normalized,prefix) in enumerate(cases):
            trace=self.trace("roles"+str(index));cs=self.candidates(1);fam=[ChallengeFamily("F1","Test one B-confirmable contrast.",["C1"])]
            outputs=generate_families("X",original,cs,self.evaluations(cs),fam,"veracity",self.cfg,LLMClient(self.cfg,trace,True),self.prompts,trace,normalized_main_claim=normalized)
            self.assertTrue(outputs[0].format_success);self.assertTrue(outputs[0].template.startswith(prefix))
            user=read_json(trace.directory/"calls/L00001.json")["user_prompt"]
            self.assertIn("Normalized main proposition (A = claimant, B = verifier):\n"+normalized,user)
            if index==4:
                self.assertIn("flooded",outputs[0].template)
                self.assertIn("deliberately misleading flooding",outputs[0].verifier_fill_rule)
        with self.assertRaises(TypeError):
            generate_families("X","claim",[],[],[],"veracity",self.cfg,LLMClient(self.cfg,self.trace("missing_root"),True),self.prompts,self.trace("missing_root_trace"))

    def test_13_duplicates_marked_and_source_attribution_uses_selected_member(self):
        trace=self.trace();cs=self.candidates(2);cs[1].source_type="unexpressed_element"
        families=[ChallengeFamily("F1","Revision aspect.",["C1","C2"]),ChallengeFamily("F2","Another mechanism.",["C1"])]
        outputs=generate_families("X","paper claim",cs,self.evaluations(cs),families,"veracity",self.cfg,LLMClient(self.cfg,trace,True),self.prompts,trace,normalized_main_claim="A helped B revise B's paper.")
        self.assertEqual(len(outputs),2);self.assertEqual(outputs[1].exact_duplicate_of,[outputs[0].call_id])
        self.assertEqual(outputs[0].selected_candidate_id,"C2")
        from cfqg.source_metrics import source_counts
        metrics=source_counts(cs,cs,self.evaluations(cs),families,outputs)["by_source_type"]
        self.assertEqual(metrics["unexpressed_element"]["generation_attempts"],1)
        self.assertEqual(metrics["anchored_refinement"]["families_contributed"],2)
        self.assertTrue(all(o.semantic_status=="not_assessed" and o.requires_verifier_confirmation for o in outputs))

    def test_14_complete_cli_resume_reports_and_hash_checks(self):
        cfg=copy.deepcopy(self.cfg)
        for key in ("registry_path","prompts_path","assets_manifest_path"):cfg[key]=str(ROOT/cfg[key])
        cfg["dataset"]["input_path"]=str(ROOT/"examples/claims.jsonl")
        config=self.root/"config.json";write_json(config,{k:v for k,v in cfg.items() if not k.startswith("_")})
        args=["--config",str(config),"--mock","--all","--output",str(self.root/"batch")]
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(args+["--check-config"]),0);self.assertEqual(main(args),0)
        summary=read_json(self.root/"batch/summary.json")
        self.assertEqual(summary["claims_processed"],3);self.assertEqual(summary["statuses"],{"success":3})
        self.assertEqual(summary["latest_attempt_totals"]["api_requests"],0)
        self.assertEqual(summary["semantic_verified_count"],0);self.assertIsNone(summary["empirical_discriminability"])
        self.assertNotIn("objective_gold_accuracy",summary)
        csv=(self.root/"batch/results.csv").read_text(encoding="utf-8-sig").splitlines()[0]
        for key in ("selected_candidate_id","template","verifier_fill_rule","illustrative_example"):self.assertIn(key,csv)
        for key in ("false_premise","question","representative_candidate_id"):self.assertNotIn(key,csv)
        with contextlib.redirect_stdout(io.StringIO()):self.assertEqual(main(args+["--resume"]),0)
        self.assertEqual(read_json(self.root/"batch/batch_manifest.json")["history"],[])

    def test_15_all_pipeline_statuses_and_partial_feasibility(self):
        def fixture(stage,user,cid):
            if stage=="expansion":return "[NO_EXPANSION]\nreason: No fixture tail.\n[/NO_EXPANSION]"
            return mock_response(stage,user,cid)
        def no_slots(stage,user,cid):
            if stage=="decomposition":return decomp("A met B.")
            return fixture(stage,user,cid)
        with patch("cfqg.mock.mock_response",side_effect=no_slots):self.assertEqual(self.run_mock("empty")["status"],"no_candidate_slots")
        empty=read_json(self.root/"empty/run_manifest.json")
        self.assertEqual(empty["decomposition_completed_count"],1)
        self.assertEqual(empty["decomposition_failed_count"],0)
        for label in ("parser","api"):
            def failed_root(stage,user,cid):
                if stage=="decomposition":
                    if label=="api":raise OSError("synthetic decomposition API failure")
                    return "bad decomposition"
                return fixture(stage,user,cid)
            with patch("cfqg.mock.mock_response",side_effect=failed_root):result=self.run_mock("root_"+label)
            self.assertEqual(result["status"],"failed");self.assertEqual(result["failed_stage"],"decomposition")
            self.assertEqual(result["decomposition_failed_node_ids"],["N1"])
            self.assertEqual(result["decomposition_failed_count"],1)
            self.assertTrue(result["decomposition_errors"][0]["call_id"])
            self.assertTrue(result["decomposition_errors"][0]["error"])
        def partial_decomposition(stage,user,cid):
            if stage=="expansion":
                if "Source kind: entity" in user:return "[NO_EXPANSION]\nreason: No entity fixture.\n[/NO_EXPANSION]"
                return expansion("A gave B feedback.",kind="situation",o="B",semantic="A=provider; B=recipient")
            if stage=="decomposition" and "Target node: A gave B feedback." in user:return "bad child decomposition"
            return mock_response(stage,user,cid)
        with patch("cfqg.mock.mock_response",side_effect=partial_decomposition):part=self.run_mock("decomposition_partial")
        self.assertEqual(part["status"],"partial");self.assertGreater(part["decomposition_failed_count"],0)
        self.assertGreater(part["challenges_format_successful"],0)
        for failed_stage in ("generation","feasibility"):
            def multiple_errors(stage,user,cid):
                return "bad stage" if stage==failed_stage else partial_decomposition(stage,user,cid)
            with patch("cfqg.mock.mock_response",side_effect=multiple_errors):combined=self.run_mock("combined_"+failed_stage)
            self.assertEqual(combined["status"],"failed");self.assertEqual(combined["failed_stage"],failed_stage)
            self.assertIn("decomposition",combined["failed_stages"])
        budget=self.cfg["decomposition"]["max_calls_per_claim"]
        self.cfg["decomposition"]["max_calls_per_claim"]=0
        with patch("cfqg.mock.mock_response",side_effect=fixture):skipped=self.run_mock("budget_skipped")
        self.cfg["decomposition"]["max_calls_per_claim"]=budget
        self.assertEqual(skipped["status"],"no_candidate_slots")
        self.assertEqual(skipped["decomposition_failed_count"],0)
        self.assertEqual(skipped["decomposition_skipped_budget_node_ids"],["N1"])
        self.assertNotIn("decomposition",skipped["totals"]["calls_by_stage"])
        for label,kind in [("reject","no_feasible_family"),("abstain","all_abstained"),("fail","failed"),("feasfail","failed")]:
            def special(stage,user,cid):
                if label=="reject" and stage=="feasibility":return mock_response(stage,user,cid).replace("relevant: yes","relevant: no")
                if label=="abstain" and stage=="generation":return "[NO_CHALLENGE]\nreason: Cannot construct.\n[/NO_CHALLENGE]"
                if label=="fail" and stage=="generation":return "bad generation"
                if label=="feasfail" and stage=="feasibility":return "bad feasibility"
                return fixture(stage,user,cid)
            with patch("cfqg.mock.mock_response",side_effect=special):self.assertEqual(self.run_mock(label)["status"],kind)
        self.cfg["feasibility"]["batch_size"]=1
        def partial(stage,user,cid):
            if stage=="feasibility" and "[C1]" in user:return "bad C1"
            return fixture(stage,user,cid)
        with patch("cfqg.mock.mock_response",side_effect=partial):result=self.run_mock("partial")
        self.assertEqual(result["status"],"partial");self.assertEqual(result["feasibility_failed_ids"],["C1"])
        self.assertEqual(result["generation_format_success"],1)
        # Mixed successful / abstaining families is partial even with no generation errors.
        self.cfg["feasibility"]["batch_size"]=10
        def mixed(stage,user,cid):
            if stage=="family":return "[ASSIGNMENTS]\nC1 | N1\nC2 | N2\n[/ASSIGNMENTS]\n[NEW_FAMILIES]\nN1 | first mechanism\nN2 | second mechanism\n[/NEW_FAMILIES]"
            if stage=="generation" and "[C2]" in user:return "[NO_CHALLENGE]\nreason: No template.\n[/NO_CHALLENGE]"
            return fixture(stage,user,cid)
        with patch("cfqg.mock.mock_response",side_effect=mixed):self.assertEqual(self.run_mock("mixed")["status"],"partial")

    def test_16_recovery_reuses_successful_family_prefix_and_evaluations(self):
        self.cfg["family"]["batch_size"]=1
        sent=0
        def bad(stage,user,cid):
            nonlocal sent
            if stage=="expansion":return "[NO_EXPANSION]\nreason: None.\n[/NO_EXPANSION]"
            if stage=="family":
                sent+=1
                if sent==2:return "bad second family batch"
            return mock_response(stage,user,cid)
        with patch("cfqg.mock.mock_response",side_effect=bad):failed=self.run_mock("failed")
        self.assertEqual(failed["status"],"failed");self.assertEqual(failed["atomic_attempts"],12)
        self.assertEqual(read_json(self.root/"failed/family_state.json")["processed_candidate_ids"],["C1"])
        before=(self.root/"failed/run_manifest.json").read_bytes()
        recovered=recover_postprocess(self.root/"failed",self.cfg,self.root/"recovered",True)
        self.assertEqual(recovered["status"],"success")
        for stage in ("initialization","expansion","decomposition","feasibility"):self.assertNotIn(stage,recovered["totals"]["calls_by_stage"])
        self.assertEqual(recovered["totals"]["calls_by_stage"]["family"],1)
        self.assertEqual(before,(self.root/"failed/run_manifest.json").read_bytes())
        self.assertEqual(recovered["atomic_attempts"],12)
        self.assertTrue((self.root/"recovered/graph_final.json").exists())
        self.cfg["feasibility"]["batch_size"]=1
        def partial(stage,user,cid):
            if stage=="feasibility" and "[C1]" in user:return "bad"
            return mock_response(stage,user,cid)
        with patch("cfqg.mock.mock_response",side_effect=partial):failed=self.run_mock("partial")
        self.assertEqual(failed["status"],"partial")
        result=recover_postprocess(self.root/"partial",self.cfg,self.root/"partial_recovered",True)
        self.assertEqual(result["status"],"success");self.assertEqual(result["totals"]["calls_by_stage"]["feasibility"],1)
        # Another partial recovery remains recoverable and preserves a complete saved graph.
        with patch("cfqg.mock.mock_response",side_effect=partial):
            again=recover_postprocess(self.root/"partial",self.cfg,self.root/"still_partial",True)
        self.assertEqual(again["status"],"partial")
        final=recover_postprocess(self.root/"still_partial",self.cfg,self.root/"chain_recovered",True)
        self.assertEqual(final["status"],"success")

        # Three families: preserve F1/F2 successes, call only the failed F3.
        self.cfg["pricing"].update(input_per_million=1.5,output_per_million=2.0)
        self.cfg["family"]["batch_size"]=10
        def three_families(stage,user,cid):
            if stage=="expansion":return "[NO_EXPANSION]\nreason: No tail.\n[/NO_EXPANSION]"
            if stage=="decomposition":
                return decomp("A helped B revise B's paper.").replace("[/OPEN_SLOTS]",
                    "F1.assisted_activity | anchored_refinement | another aspect of the revision help | B's paper\n[/OPEN_SLOTS]")
            if stage=="family":
                import re
                ids=re.findall(r"^\[(C[0-9]+)\]",user,re.M)
                return "[ASSIGNMENTS]\n"+"\n".join(c+" | N"+c[1:] for c in ids)+"\n[/ASSIGNMENTS]\n[NEW_FAMILIES]\n"+"\n".join("N"+c[1:]+" | Revision mechanism "+c for c in ids)+"\n[/NEW_FAMILIES]"
            return mock_response(stage,user,cid)
        def fail_third(stage,user,cid):
            if stage=="generation" and "[C3]" in user:return "bad third generation"
            return three_families(stage,user,cid)
        with patch("cfqg.mock.mock_response",side_effect=fail_third):original=self.run_mock("generation_source")
        self.assertEqual(original["status"],"partial")
        source=self.root/"generation_source"
        old_challenges=lines(source/"challenges.jsonl")
        snapshots={p.relative_to(source):p.read_bytes() for p in source.rglob('*') if p.is_file()}
        with patch("cfqg.mock.mock_response",side_effect=three_families):
            restored=recover_postprocess(source,self.cfg,self.root/"generation_restored",True)
        self.assertEqual(restored["status"],"success")
        self.assertEqual(restored["totals"]["calls_by_stage"],{"generation":1})
        self.assertEqual(restored["totals"]["calls"],1);self.assertEqual(restored["totals"]["api_requests"],0)
        self.assertEqual(restored["generation_attempts"],1);self.assertEqual(restored["generation_format_success"],1)
        self.assertEqual(restored["generation_reused_count"],2);self.assertEqual(restored["challenges_format_successful"],3)
        new_challenges=lines(self.root/"generation_restored/challenges.jsonl")
        self.assertEqual(new_challenges[:2],old_challenges[:2])
        for path,content in snapshots.items():self.assertEqual((source/path).read_bytes(),content)
        reused=lines(self.root/"generation_restored/generation_reuse.jsonl")
        self.assertEqual([r["family_id"] for r in reused],["F1","F2"])
        self.assertTrue(all(not r["charged_new_call"] and r["source_run"]==str(source.resolve()) for r in reused))
        self.assertEqual(restored["historical_lineage_totals"]["calls"],original["totals"]["calls"])
        self.assertEqual(restored["cumulative_lineage_totals"]["calls"],original["totals"]["calls"]+1)
        self.assertIsNone(restored["totals"]["estimated_cost"])
        # F2 abstention is deliberately retried, never reused.
        def abstain_second(stage,user,cid):
            if stage=="generation" and "[C2]" in user:return "[NO_CHALLENGE]\nreason: Cannot construct.\n[/NO_CHALLENGE]"
            return fail_third(stage,user,cid)
        with patch("cfqg.mock.mock_response",side_effect=abstain_second):self.run_mock("abstention_source")
        with patch("cfqg.mock.mock_response",side_effect=three_families):
            abstention_recovered=recover_postprocess(self.root/"abstention_source",self.cfg,self.root/"abstention_recovered",True)
        self.assertEqual(abstention_recovered["generation_reused_count"],1)
        self.assertEqual(abstention_recovered["totals"]["calls_by_stage"]["generation"],2)
        def abstain_only_second(stage,user,cid):
            if stage=="generation" and "[C2]" in user:return "[NO_CHALLENGE]\nreason: Cannot construct.\n[/NO_CHALLENGE]"
            return three_families(stage,user,cid)
        with patch("cfqg.mock.mock_response",side_effect=abstain_only_second):
            self.assertEqual(self.run_mock("only_abstention")["status"],"partial")
        with patch("cfqg.mock.mock_response",side_effect=three_families):
            only_abstention=recover_postprocess(self.root/"only_abstention",self.cfg,self.root/"only_abstention_restored",True)
        self.assertEqual(only_abstention["generation_reused_count"],2)
        self.assertEqual(only_abstention["totals"]["calls_by_stage"],{"generation":1})
        # Deterministic provider-usage fixture checks the cost arithmetic without network calls.
        from cfqg.llm_client import LLMResponse
        class KnownUsageMock(LLMClient):
            def call(client,stage,system,user):
                call=client.trace.begin_call(stage,client.cfg["model"][stage],{},system,user)
                text=three_families(stage,user,call["call_id"])
                client.trace.finish_call(call,{"mock":True},text,{"prompt_tokens":10,"completion_tokens":5},0.0)
                return LLMResponse(text,call["call_id"])
        with patch("cfqg.recover.LLMClient",KnownUsageMock):
            usage_result=recover_postprocess(source,self.cfg,self.root/"known_usage",True)
        self.assertEqual(usage_result["totals"]["calls"],1)
        self.assertEqual(usage_result["totals"]["input_tokens"],10)
        self.assertEqual(usage_result["totals"]["output_tokens"],5)
        self.assertAlmostEqual(usage_result["totals"]["estimated_cost"],0.000025)
        self.assertIsNone(usage_result["cumulative_lineage_totals"]["estimated_cost"])
        # New eligibility changes F1 membership: regenerate that family.
        def merged_family(stage,user,cid):
            if stage=="family":return "[ASSIGNMENTS]\nC1 | N1\nC2 | N1\nC3 | N1\n[/ASSIGNMENTS]\n[NEW_FAMILIES]\nN1 | Combined revision mechanism\n[/NEW_FAMILIES]"
            return three_families(stage,user,cid)
        def missing_second(stage,user,cid):
            if stage=="feasibility" and "[C2]" in user:return "unavailable C2"
            return mock_response(stage,user,cid) if stage=="family" else three_families(stage,user,cid)
        with patch("cfqg.mock.mock_response",side_effect=missing_second):self.run_mock("changed_members")
        with patch("cfqg.mock.mock_response",side_effect=merged_family):
            changed=recover_postprocess(self.root/"changed_members",self.cfg,self.root/"changed_members_recovered",True)
        self.assertEqual(changed["status"],"success");self.assertEqual(changed["generation_reused_count"],0)
        self.assertEqual(changed["totals"]["calls_by_stage"]["generation"],1)
        # Even identical members cannot reuse an output when candidate content changes.
        from cfqg.generate import reusable_generation_successes
        from cfqg.report import read_jsonl_if_exists
        pool=[Candidate(**c) for c in read_jsonl_if_exists(source/"candidates.jsonl")]
        families=[ChallengeFamily(**f) for f in read_json(source/"families.json")]
        saved={"source_run":str(source),"families":plain(families),"candidates":plain(pool),"challenges":old_challenges}
        pool[0].known_constraint="changed constraint"
        checked=reusable_generation_successes(self.record["claim_id"],pool,families,saved,self.trace("changed_candidate"))
        self.assertNotIn("F1",checked);self.assertIn("F2",checked)

    def test_17_replay_new_schema_and_readonly_old_contract(self):
        self.run_mock();result=replay_prefix(self.root/"run",3,self.cfg,self.root/"prefix",True,True)
        self.assertEqual(result["status"],"success")
        original=read_json(self.root/"run/run_manifest.json")
        stale=copy.deepcopy(original);stale["prompt_versions"]["generation"]=read_json(ROOT/"docs/prompt_digest_changes.json")["stages"]["generation"]["before"]
        stale.update(status="failed",failed_stage="generation")
        write_json(self.root/"run/run_manifest.json",stale)
        with self.assertRaisesRegex(ValueError,"assets changed"):
            recover_postprocess(self.root/"run",self.cfg,self.root/"stale_assets",True)
        write_json(self.root/"run/run_manifest.json",original)
        manifest=read_json(self.root/"run/run_manifest.json");manifest.update(protocol_version="auto_objective_v3",contract_revision="minimal_prompt_v3")
        write_json(self.root/"run/run_manifest.json",manifest)
        with self.assertRaises(ValueError):replay_prefix(self.root/"run",3,self.cfg,self.root/"wrong",True,True)
        with self.assertRaises(ValueError):recover_postprocess(self.root/"run",self.cfg,self.root/"bad_recover",True)
        self.assertEqual(replay_prefix(self.root/"run",3,self.cfg,self.root/"readonly",False,True)["status"],"legacy_read_only")

    def test_18_single_transport_attempt_secrets_and_nonoverwriting_run(self):
        trace=self.trace();client=LLMClient(self.cfg,trace,False)
        with patch.object(client.opener,"open",side_effect=OSError("unit-secret-never-publish")) as opened:
            with self.assertRaises(LLMError):client.call("generation","system","user")
        self.assertEqual(opened.call_count,1);self.assertEqual(trace.totals["failed_calls"],1)
        for path in trace.directory.rglob("*.json"):self.assertNotIn("unit-secret-never-publish",path.read_text(encoding="utf-8"))
        # An existing completed attempt cannot be overwritten.
        original=self.run_mock("protected_attempt")
        manifest=self.root/"protected_attempt/run_manifest.json"
        before=manifest.read_bytes()
        with self.assertRaises(ValueError):self.run_mock("protected_attempt")
        self.assertEqual(manifest.read_bytes(),before)
        self.assertEqual(original["protocol_version"],PROTOCOL_VERSION)

        reasoning_trace=self.trace("reasoning_metadata")
        reasoning_client=LLMClient(self.cfg,reasoning_trace,True);reasoning_client.console_progress=True
        console=io.StringIO()
        with contextlib.redirect_stdout(console):reasoning_client.call("generation","system","[C1]\npaper")
        self.assertIn("reasoning_tokens=not_reported",console.getvalue())
        self.assertIsNone(read_json(reasoning_trace.directory/"calls/L00001.json")["reasoning_tokens"])
        self.assertEqual(reasoning_trace.totals["reasoning_tokens_not_reported_calls"],1)
        for value in (0,3):
            record=reasoning_trace.begin_call("generation","unit-model",{},"system","user")
            reasoning_trace.finish_call(record,{},"ok",{"prompt_tokens":1,"completion_tokens":3,"completion_tokens_details":{"reasoning_tokens":value}},0.0)
            self.assertEqual(record["reasoning_tokens"],value)
        self.assertEqual(reasoning_trace.totals["reported_reasoning_tokens"],3)
        self.assertEqual(reasoning_trace.totals["reasoning_tokens_not_reported_calls"],1)
