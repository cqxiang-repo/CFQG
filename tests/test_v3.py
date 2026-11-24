import ast
import contextlib
import copy
import io
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT=Path(__file__).resolve().parents[1]
from cfqg.config import load_config,validate,validate_assets,ConfigError
from cfqg.schema import Node,CoreFE,Candidate,EntityMention,FeasibilityResult,ChallengeFamily,Challenge,plain,PROTOCOL_VERSION,CONTRACT_REVISION
from cfqg.dataset import load_claims
from cfqg.graph_store import GraphStore
from cfqg.parsers import parse_initialization,parse_decomposition,parse_expansion,parse_feasibility,parse_families,parse_challenge,ParseError
from cfqg.entities import register_mentions
from cfqg.registry import Registry
from cfqg.prompts import PromptLibrary
from cfqg.logging import TraceRecorder
from cfqg.llm_client import LLMClient,LLMError
from cfqg.pipeline import run_claim,postprocess
from cfqg.feasibility import evaluate_in_batches,cache_key,FeasibilityError
from cfqg.families import global_cluster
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


def init(text="A borrowed B's car.",objective="identity",x="A",o="none",kind="situation"):
    return "[OBJECTIVE]\ntype: {}\n[/OBJECTIVE]\n[NODE 1]\npredicate: experience\ntext: {}\nkind: {}\nx: {}\no: {}\n[/NODE]".format(objective,text,kind,x,o)


def expansion(text="A wanted to rest.",kind="state",x="A",o="none",affected="A"):
    return "[EXPANSION]\ntext: {}\nkind: {}\nx: {}\no: {}\naffected_participant: {}\n[/EXPANSION]".format(text,kind,x,o,affected)


class V3Tests(unittest.TestCase):
    def setUp(self):
        parent=ROOT/"runs"/"auto_objective_v3"/"_tests";parent.mkdir(parents=True,exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(dir=str(parent));self.root=Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        self.cfg=copy.deepcopy(load_config(ROOT/"config.example.json"))
        self.cfg["feasibility"]["cache_path"]=str(self.root/"cache")
        self.cfg["model"]=dict.fromkeys(self.cfg["model"],"unit-model")
        self.cfg["api"]["api_key"]="unit-secret-never-publish"
        self.cfg["api"]["api_key_env"]="CFQG_UNIT_KEY_UNUSED"
        self.cfg["api"]["base_url_env"]="CFQG_UNIT_URL_UNUSED"
        self.cfg["logging"]["console_progress"]=False
        self.registry=Registry(ROOT/"config/atomic_registry_v3_en.json");self.prompts=PromptLibrary(ROOT/"prompts/v3")
        self.record={"claim_id":"BORROW","claim":"I borrowed your car last week."}

    def trace(self,name="trace",objective="identity"):
        trace=TraceRecorder(self.root/name,self.record,self.cfg,42,self.registry,self.prompts,True)
        if objective:trace.set_prediction(objective)
        return trace

    def run_mock(self,name="run",record=None):
        return run_claim(record or self.record,self.cfg,self.root/name,42,True)

    def candidates(self,n=2):
        return [Candidate("C{}".format(i),"detail_{}".format(i),"Experience detail {}.".format(i),None,"S{}".format(i),"N1","unresolved_slot",
            [{"node_id":"N1","text":"A borrowed B's car.","relation":None}],"asserted",0,["C{}".format(i)],["S{}".format(i)]) for i in range(1,n+1)]

    def evaluations(self,candidates):
        return [FeasibilityResult(c.id,"Testable detail "+c.id,True,True,True,["condition_"+c.id+": B confirms the actual detail and falsity"],"Conditional only.") for c in candidates]

    def test_01_claim_only_and_gold_import(self):
        for suffix,body in [(".jsonl",json.dumps(self.record)+"\n"),(".txt",self.record["claim"]+"\n")]:
            path=self.root/("input"+suffix);path.write_text(body,encoding="utf-8")
            self.assertEqual(load_claims(path)[0]["claim"],self.record["claim"])
        path=self.root/"gold.json";write_json(path,[{**self.record,"verification_objective":"veracity"}])
        record=load_claims(path)[0]
        self.assertEqual(record["gold_verification_objective"],"veracity");self.assertNotIn("verification_objective",record)
        with contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):parser().parse_args(["--objective","identity"])
        bad=copy.deepcopy(self.cfg);bad["generation"]["target_k"]=3
        with self.assertRaises(ConfigError):validate(bad)

    def test_02_initialization_strict_roles_scope_and_multiroot(self):
        fixtures=[("A helped B revise B's paper.","A","B","situation"),("A did not camp.","A","none","situation"),
            ("A tried to visit B.","A","B","situation"),("A wanted to summit.","A","none","state"),
            ("A told B that C climbed a mountain.","A","B","situation"),("A was helped by B.","B","A","situation"),
            ("A told C about camping.","A","C","situation"),("A camped last Wednesday.","A","none","situation")]
        for text,x,o,kind in fixtures:
            result=parse_initialization(init(text,x=x,o=o,kind=kind));self.assertEqual(result.nodes[0]["text"],text)
            self.assertEqual(result.nodes[0]["roles"],{"x":x,"others":[] if o=="none" else [o]})
        raw=init("A tried to visit B.",x="A",o="B")
        second="[NODE 2]\npredicate: attempt_visit\ntext: B tried to visit A.\nkind: situation\nx: B\no: A\n[/NODE]"
        result=parse_initialization(raw+"\n"+second+"\n[RELATIONS]\n1 | reciprocal | 2\n[/RELATIONS]")
        self.assertEqual(result.relations,[(1,"reciprocal",2)])
        for bad in [raw.replace("kind: situation","kind: entity"),raw.replace("o: B","o: B\nmodality: attempt"),raw.replace("type: identity","type: unknown"),raw.replace("NODE 1","NODE 2"),raw.replace("x: A","x: C")]:
            with self.assertRaises(ParseError):parse_initialization(bad)

    def test_03_prediction_ignores_gold_and_ambiguous_stops(self):
        first=self.run_mock("a",{**self.record,"verification_objective":"identity","hidden_story":"NEVER_INFER_FROM_THIS"})
        second=self.run_mock("b",{**self.record,"verification_objective":"veracity"})
        self.assertEqual(first["predicted_objective"],second["predicted_objective"])
        self.assertEqual(first["objective_source"],"llm_initialization")
        for name in ["a","b"]:
            call=read_json(self.root/name/"calls/L00001.json")
            self.assertNotIn("NEVER_INFER_FROM_THIS",call["user_prompt"]);self.assertNotIn("objective",call["user_prompt"].lower())
        self.assertEqual(read_json(self.root/"a/calls/L00001.json")["user_prompt"],read_json(self.root/"b/calls/L00001.json")["user_prompt"])
        ambiguous=self.run_mock("ambiguous",{"claim_id":"AMB","claim":"I helped you revise your paper."})
        self.assertEqual(ambiguous["status"],"objective_ambiguous");self.assertEqual(ambiguous["totals"]["calls_by_stage"],{"initialization":1})
        self.assertTrue((self.root/"ambiguous/initialization.json").exists());self.assertFalse((self.root/"ambiguous/feasibility.jsonl").exists())
        error=self.run_mock("error",{"claim_id":"BAD","claim":"???"});self.assertEqual(error["status"],"initialization_error")

    def test_04_decomposition_entities_slots_and_unknown_nouns(self):
        text="A helped B revise B's paper.";raw=mock_response("decomposition","Target proposition:\n"+text+"\nTarget predicate: help","1")
        frame,fes,mentions=parse_decomposition(raw,text)
        graph=GraphStore();node=graph.add_node(text=text,kind="situation",roles={"x":"A","others":["B"]});graph.initial_roots=[node.id]
        graph.add_slots(node,fes,0);register_mentions(graph,node,mentions,0,self.trace());register_mentions(graph,node,mentions,0,self.trace("again"))
        self.assertEqual({s.role for s in graph.slots},{"document","revision_aspect"})
        self.assertEqual(len(graph.nodes),2);self.assertIn(("N2","ObjectUse"),self.registry.legal_actions(graph,{},2))
        self.assertFalse(any(a[0].startswith("S") for a in self.registry.legal_actions(graph,{},2)))
        unknown="A used a drawing tablet and a graphics card."
        good="[FRAME]\nname: use_equipment\n[/FRAME]\n[CORE_FE]\nNONE\n[/CORE_FE]\n[ENTITIES]\na drawing tablet | tool\na graphics card | artifact\n[/ENTITIES]"
        self.assertEqual(len(parse_decomposition(good,unknown)[2]),2)
        for bad in [raw.replace("document | partial","document | partial | extra"),raw.replace("B's paper | artifact","invented laptop | artifact"),raw.replace("B's paper | artifact","A | person"),raw.replace("B's paper | artifact","last Wednesday | place")]:
            with self.assertRaises(ParseError):parse_decomposition(bad,text)

    def test_05_supplied_assets_registry_schema_and_py310_grammar(self):
        validate_assets(self.cfg,self.registry,self.prompts)
        self.assertEqual(len(self.registry.by_name),23);self.assertEqual(sum(r["output_mode"]=="proposition" for r in self.registry.by_name.values()),22)
        self.assertTrue(self.registry.data["relations"][0]["description"].isascii())
        self.assertFalse(any(r["name"]=="isFilledBy" and r["output_mode"]=="proposition" for r in self.registry.by_name.values()))
        for templates in self.prompts.templates.values():
            for text in templates.values():
                for forbidden in ["Protocol:","SCOPED CONTRACT REVISION","valid_definition","discriminability_assessment"]:self.assertNotIn(forbidden,text)
        for cls in [Node,Candidate,Challenge]:
            for old in ["modality","local_modality","inherited_scope","test_mechanism","source_origin","variant_index","valid_definition"]:self.assertNotIn(old,cls.__dataclass_fields__)
        for path in list((ROOT/"src").rglob("*.py"))+list((ROOT/"scripts").glob("*.py"))+list((ROOT/"tests").glob("*.py")):
            ast.parse(path.read_text(encoding="utf-8-sig"),filename=str(path),feature_version=(3,10))
        data=copy.deepcopy(self.registry.data);data["relations"][0]["notes"]="unused";path=self.root/"bad_registry.json";write_json(path,data)
        with self.assertRaises(ValueError):Registry(path)

    def test_06_expansion_forms_and_admission_directions(self):
        graph=GraphStore();node=graph.add_node(text="A told C about camping.",kind="situation",roles={"x":"A","others":["C"]})
        cases=[("xWant",expansion(),True),("xWant",expansion("A climbed a mountain."),False),
            ("oReact",expansion("C felt calm.",x="C",affected="C"),True),("oReact",expansion("B felt calm.",x="B",affected="B"),False),
            ("HasSubEvent",expansion("A prepared equipment.","situation",affected="none"),True),
            ("HasSubEvent","[EXPANSION]\ntext: tent\nkind: entity\nentity_type: artifact\n[/EXPANSION]",False)]
        for relation,raw,expected in cases:self.assertEqual(hard_admission((node.id,relation),parse_expansion(raw),graph,self.registry,2)["accepted"],expected)
        for relation,kind in [("AtLocation","place"),("MadeUpOf","artifact")]:
            entity=graph.add_node(text="a car",kind="entity",entity_type="artifact")
            parsed=parse_expansion("[EXPANSION]\ntext: a component\nkind: entity\nentity_type: "+kind+"\n[/EXPANSION]")
            self.assertTrue(hard_admission((entity.id,relation),parsed,graph,self.registry,2)["accepted"])
        car=graph.add_node(text="a car",kind="entity",entity_type="artifact")
        use=parse_expansion(expansion("A used the car for transport.","situation",affected="none"))
        self.assertTrue(hard_admission((car.id,"ObjectUse"),use,graph,self.registry,2)["accepted"])
        self.assertTrue(parse_expansion("[NO_EXPANSION]\nreason: no defensible purpose\n[/NO_EXPANSION]")["no_expansion"])
        with self.assertRaises(ParseError):parse_expansion(expansion().replace("o: none","o: none\nmodality: want"))

    def test_07_search_reproducibility_budgets_and_failed_actions(self):
        a=self.run_mock("a");b=self.run_mock("b")
        self.assertEqual(a["atomic_attempts"],12);self.assertLessEqual(a["totals"]["calls_by_stage"]["decomposition"],16)
        def actions(name):return [e["selected_action"] for e in lines(self.root/name/"events.jsonl") if e["event_type"]=="action_selected"]
        self.assertEqual(actions("a"),actions("b"))
        counter=0
        def bad(stage,user,cid):
            nonlocal counter
            if stage=="expansion":
                counter+=1
                if counter%3==0:raise OSError("synthetic transport error")
                return "[NO_EXPANSION]\nreason: not applicable\n[/NO_EXPANSION]" if counter%3==1 else "bad format"
            return mock_response(stage,user,cid)
        with patch("cfqg.mock.mock_response",side_effect=bad):failed=self.run_mock("fail")
        self.assertEqual(failed["atomic_attempts"],12);self.assertEqual(failed["no_tail"],4);self.assertEqual(failed["atomic_failed"],8)
        state=reconstruct(self.root/"a",12);self.assertTrue(all(n["atomic_depth"]<=2 for n in state["graph"]["nodes"]))
        self.assertEqual(state["expansion_calls"],12)

    def test_08_slot_only_pool_dedup_and_opt_in_anchors(self):
        graph=GraphStore();root=graph.add_node(text="A was at Riverside.",kind="state");graph.initial_roots=[root.id]
        graph.decompositions[root.id]={"core_fes":[CoreFE("place","filled","Riverside","Place.")]}
        self.assertEqual(graph.candidates(self.cfg["candidates"]),[])
        graph.add_slots(root,[CoreFE("detail","unresolved",None,"Detail."),CoreFE("detail","unresolved",None,"Detail.")],0)
        raw=graph.candidates(self.cfg["candidates"]);unique=exact_evaluation_pool(raw)
        self.assertEqual(len(unique),1);self.assertEqual(unique[0].original_candidate_ids,["C1","C2"]);self.assertEqual(unique[0].source_slot_ids,["S1","S2"])
        self.assertTrue(all(c.source_type.endswith("_slot") for c in raw))
        enabled={**self.cfg["candidates"],"include_filled_anchors":True}
        self.assertEqual(graph.candidates(enabled)[-1].source_type,"contrastable_anchor")
        graph.nodes[root.id].epistemic_status="hypothetical"
        self.assertIn("hypothetical filled value",compact_candidate_context(graph.candidates(enabled)[-1]))

    def test_09_six_field_feasibility_strict_and_empty_conditions(self):
        raw="[C1]\ntarget: Car operating condition.\nrelevant: yes\nverifier_can_check: yes\nfalse_premise_possible: yes\nconditions: []\nreason: Conditions are not available.\n[/C1]"
        self.assertFalse(parse_feasibility(raw,["C1"])[0].potentially_checkable)
        valid=raw.replace("conditions: []","conditions: [\"B independently confirms the correct condition and falsity\"]")
        self.assertTrue(parse_feasibility(valid,["C1"])[0].potentially_checkable)
        for bad in [valid.replace("relevant: yes","relevant: true"),valid.replace("conditions: [","objective: identity\nconditions: ["),valid.replace("conditions: [","conditions: not_json ["),valid+"\n"+valid]:
            with self.assertRaises(ParseError):parse_feasibility(bad,["C1"])

    def test_10_cache_keys_cover_prediction_context_and_model(self):
        candidates=self.candidates(1);trace=self.trace();client=LLMClient(self.cfg,trace,True)
        first=evaluate_in_batches(self.record["claim"],candidates,"identity",self.cfg,client,self.prompts,trace)
        before=trace.totals["calls"]
        evaluate_in_batches(self.record["claim"],candidates,"identity",self.cfg,client,self.prompts,trace)
        self.assertEqual(before,trace.totals["calls"])
        evaluate_in_batches(self.record["claim"],candidates,"veracity",self.cfg,client,self.prompts,trace)
        self.assertEqual(before+1,trace.totals["calls"])
        key=cache_key("claim","identity",candidates[0],self.cfg,client,self.prompts)
        changed=copy.deepcopy(self.cfg);changed["model"]["feasibility"]="other-model"
        self.assertNotEqual(key,cache_key("claim","identity",candidates[0],changed,client,self.prompts))
        self.assertNotIn("source_origin",compact_candidate_context(candidates[0]))

    def test_11_family_partition_representative_and_member_conditions(self):
        candidates=self.candidates(3);evaluations=self.evaluations(candidates);trace=self.trace()
        raw="[GROUP 1]\ntested_relation: Experience detail.\nvariable: detail\nfalse_premise_pattern: Change one detail.\nmembers: C3,C1,C2\n[/GROUP 1]"
        def response(stage,user,cid):return raw if stage=="family" else mock_response(stage,user,cid)
        with patch("cfqg.mock.mock_response",side_effect=response):
            families=global_cluster(self.record["claim"],candidates,evaluations,"identity",self.cfg,LLMClient(self.cfg,trace,True),self.prompts,trace)
            generate_families("X",self.record["claim"],candidates,evaluations,families,"identity",self.cfg,LLMClient(self.cfg,trace,True),self.prompts,trace)
        self.assertEqual(families[0].representative_candidate_id,"C1");self.assertNotIn("conditions",plain(families[0]))
        generation=next(read_json(p) for p in (trace.directory/"calls").glob("*.json") if read_json(p)["stage"]=="generation")
        self.assertIn("condition_C1",generation["user_prompt"]);self.assertNotIn("condition_C2",generation["user_prompt"])
        for bad in [raw.replace("members: C3,C1,C2","members: C1"),raw.replace("members: C3,C1,C2","members: C1,C1,C2"),raw.replace("variable: detail","experience: redundant\nvariable: detail")]:
            with self.assertRaises(ParseError):parse_families(bad,["C1","C2","C3"])

    def test_12_every_family_once_zero_one_two_ten_and_abstention_failure(self):
        for count in (0,1,2,10):
            trace=self.trace("gen"+str(count));candidates=self.candidates(count);evaluations=self.evaluations(candidates)
            families=[ChallengeFamily("F"+str(i),"Experience detail.","detail","Change a detail.",[c.id],c.id) for i,c in enumerate(candidates,1)]
            sent=0
            def response(stage,user,cid):
                nonlocal sent
                sent+=1
                if count==10 and sent==9:return "[NO_CHALLENGE]\nreason: Required evidence is unavailable.\n[/NO_CHALLENGE]"
                if count==10 and sent==10:raise OSError("synthetic API failure")
                return mock_response(stage,user,cid)
            with patch("cfqg.mock.mock_response",side_effect=response):outputs=generate_families("X",self.record["claim"],candidates,evaluations,families,"identity",self.cfg,LLMClient(self.cfg,trace,True),self.prompts,trace)
            self.assertEqual(trace.totals["calls"],count);self.assertEqual(len(outputs),count)
            if count==10:
                self.assertEqual(sum(o.format_success for o in outputs),8);self.assertEqual(sum(o.generation_status=="abstained" for o in outputs),1);self.assertEqual(sum(o.generation_status=="failed" for o in outputs),1)
            for p in (trace.directory/"calls").glob("*.json"):
                user=read_json(p)["user_prompt"]
                for forbidden in ["F1","Protocol:","test_mechanism","source_origin","predicted_objective","family_history"]:self.assertNotIn(forbidden,user)

    def test_13_global_exact_duplicates_flagged_without_deleting_families(self):
        trace=self.trace();candidates=self.candidates(2);evaluations=self.evaluations(candidates)
        families=[ChallengeFamily("F"+str(i),"Detail.","detail","Change a detail.",[c.id],c.id) for i,c in enumerate(candidates,1)]
        outputs=generate_families("X",self.record["claim"],candidates,evaluations,families,"identity",self.cfg,LLMClient(self.cfg,trace,True),self.prompts,trace)
        self.assertEqual(len(outputs),2);self.assertEqual(outputs[1].exact_duplicate_of,[outputs[0].call_id])
        self.assertEqual(outputs[1].semantic_status,"not_assessed");self.assertTrue(all(o.requires_verifier_confirmation for o in outputs))

    def test_14_complete_mock_cli_and_same_contract_resume(self):
        cfg=copy.deepcopy(self.cfg)
        for key in ("registry_path","prompts_path","assets_manifest_path"):cfg[key]=str(ROOT/cfg[key])
        cfg["dataset"]["input_path"]=str(ROOT/"examples/claims_v3.jsonl")
        config=self.root/"config.json";write_json(config,{k:v for k,v in cfg.items() if not k.startswith("_")})
        args=["--config",str(config),"--mock","--all","--output",str(self.root/"batch")]
        with contextlib.redirect_stdout(io.StringIO()):self.assertEqual(main(args),0)
        batch=read_json(self.root/"batch/batch_manifest.json");summary=read_json(self.root/"batch/summary.json")
        self.assertEqual(summary["claims_processed"],3);self.assertEqual(summary["statuses"].get("objective_ambiguous"),1)
        self.assertEqual(summary["latest_attempt_totals"]["api_requests"],0)
        self.assertEqual(summary["semantic_verified_count"],0);self.assertIsNone(summary["empirical_discriminability"])
        for entry in batch["entries"]:
            m=entry["manifest"]
            self.assertEqual(m["contract_revision"],CONTRACT_REVISION)
            if m["status"]=="success":self.assertEqual(m["family_count"],m["generation_attempts"])
        with contextlib.redirect_stdout(io.StringIO()):self.assertEqual(main(args+["--resume"]),0)
        self.assertEqual(read_json(self.root/"batch/batch_manifest.json")["history"],[])
        self.assertTrue((self.root/"batch/results.csv").exists());self.assertTrue((self.root/"batch/report.md").exists())

    def test_15_no_slots_all_rejected_and_all_abstained(self):
        self.cfg["feasibility"]["use_cache"]=False
        def no_slots(stage,user,cid):
            if stage=="decomposition":return "[FRAME]\nname: complete_statement\n[/FRAME]\n[CORE_FE]\nNONE\n[/CORE_FE]\n[ENTITIES]\nNONE\n[/ENTITIES]"
            if stage=="expansion":return "[NO_EXPANSION]\nreason: No tail.\n[/NO_EXPANSION]"
            return mock_response(stage,user,cid)
        with patch("cfqg.mock.mock_response",side_effect=no_slots):empty=self.run_mock("empty")
        self.assertEqual(empty["status"],"no_candidate_slots");self.assertNotIn("generation",empty["totals"]["calls_by_stage"])
        def rejected(stage,user,cid):
            raw=mock_response(stage,user,cid)
            return raw.replace("relevant: yes","relevant: no") if stage=="feasibility" else raw
        with patch("cfqg.mock.mock_response",side_effect=rejected):rejected_result=self.run_mock("rejected")
        self.assertEqual(rejected_result["status"],"no_feasible_family")
        def abstain(stage,user,cid):return "[NO_CHALLENGE]\nreason: Independent facts missing.\n[/NO_CHALLENGE]" if stage=="generation" else mock_response(stage,user,cid)
        with patch("cfqg.mock.mock_response",side_effect=abstain):abstained=self.run_mock("abstained")
        self.assertEqual(abstained["status"],"all_abstained");self.assertEqual(abstained["generation_format_success"],0)

    def test_16_failure_does_not_cluster_partial_and_recovery_reuses_search(self):
        self.cfg["feasibility"]["use_cache"]=False
        def bad(stage,user,cid):return "bad family" if stage=="family" else mock_response(stage,user,cid)
        with patch("cfqg.mock.mock_response",side_effect=bad):failed=self.run_mock("failed")
        self.assertEqual(failed["atomic_attempts"],12)
        self.assertIsNone(failed["family_count"])
        before=(self.root/"failed/run_manifest.json").read_bytes()
        recovered=recover_postprocess(self.root/"failed",self.cfg,self.root/"recovered",True)
        self.assertEqual(recovered["status"],"success");self.assertNotIn("expansion",recovered["totals"]["calls_by_stage"])
        self.assertNotIn("feasibility",recovered["totals"]["calls_by_stage"])
        self.assertEqual(before,(self.root/"failed/run_manifest.json").read_bytes())
        def bad_batch(stage,user,cid):return "bad batch" if stage=="feasibility" else mock_response(stage,user,cid)
        with patch("cfqg.mock.mock_response",side_effect=bad_batch):broken=self.run_mock("broken")
        self.assertEqual(broken["status"],"failed");self.assertNotIn("family",broken["totals"]["calls_by_stage"])

    def test_17_replay_and_cross_contract_guards(self):
        result=self.run_mock();replay=replay_prefix(self.root/"run",3,self.cfg,self.root/"prefix",True,True)
        self.assertEqual(replay["status"],"success")
        manifest=read_json(self.root/"run/run_manifest.json");manifest["contract_revision"]="scoped_targets_v3";manifest["protocol_version"]="objective_v2"
        write_json(self.root/"run/run_manifest.json",manifest)
        with self.assertRaises(ValueError):replay_prefix(self.root/"run",3,self.cfg,self.root/"wrong",True,True)
        with self.assertRaises(ValueError):recover_postprocess(self.root/"run",self.cfg,self.root/"recover_wrong",True)
        readonly=replay_prefix(self.root/"run",3,self.cfg,self.root/"readonly",False,True)
        self.assertEqual(readonly["status"],"legacy_read_only")

    def test_18_transport_failure_single_attempt_and_secrets(self):
        trace=self.trace();client=LLMClient(self.cfg,trace,False)
        with patch.object(client.opener,"open",side_effect=OSError("unit-secret-never-publish")) as opened:
            with self.assertRaises(LLMError):client.call("generation","system","user")
        self.assertEqual(opened.call_count,1);self.assertEqual(trace.totals["failed_calls"],1)
        self.assertEqual(trace.totals["usage_missing_calls"],1)
        for path in trace.directory.rglob("*.json"):
            self.assertNotIn("unit-secret-never-publish",path.read_text(encoding="utf-8"))

    def test_19_legacy_golden_in_original_isolated_snapshot(self):
        directory=self.root/"legacy";directory.mkdir()
        with zipfile.ZipFile(ROOT/"legacy/scoped_targets_v3_snapshot.zip") as archive:
            for info in archive.infolist():
                target=(directory/info.filename).resolve()
                self.assertTrue(target.is_relative_to(directory.resolve()))
                if info.is_dir():target.mkdir(parents=True,exist_ok=True)
                else:target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(archive.read(info))
        code="import sys,unittest;sys.path[:0]=['src','tests'];suite=unittest.defaultTestLoader.loadTestsFromName('test_search_recovery_v2.LegacyPolicyTests.test_T15_original_V1_golden_action_sequence');r=unittest.TextTestRunner().run(suite);raise SystemExit(not r.wasSuccessful())"
        python=os.environ.get("CFQG_LEGACY_PYTHON") or shutil.which("python") or sys.executable
        result=subprocess.run([python,"-c",code],cwd=str(directory),capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
