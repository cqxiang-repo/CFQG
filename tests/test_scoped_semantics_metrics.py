import copy
import json
import random
from dataclasses import asdict
from unittest.mock import patch

from cfqg.config import validate, ConfigError
from cfqg.entities import register_mentions
from cfqg.feasibility import validate_saved_result
from cfqg.generate import generate_tasks
from cfqg.graph_store import GraphStore
from cfqg.llm_client import LLMClient
from cfqg.mock import mock_response
from cfqg.parsers import parse_feasibility, ParseError
from cfqg.pipeline import postprocess
from cfqg.report import write_batch_reports
from cfqg.schema import Candidate, ChallengeFamily, CoreFE, FeasibilityResult
from cfqg.search import search_claim
from cfqg.utils import read_json
from test_objectives_targets import V2Fixture
from test_semantic_contracts import tail


def jsonlines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


class ScopedSemanticsTests(V2Fixture):
    def filled_graph(self):
        g=GraphStore()
        root=g.add_node(text="A carried a red tent.",kind="situation",roles={"x":"A","others":[]})
        g.initial_roots=[root.id]
        child=g.add_node(text="A used a blue tent.",kind="situation",epistemic_status="hypothetical",atomic_depth=1)
        g.add_edge(root.id,child.id,"HasSubEvent","atomic",1)
        for node,color in [(root,"red"),(child,"blue")]:
            g.decompositions[node.id]={"core_fes":[CoreFE("tent_color","filled",color,"The tent color.")]}
        return g,root,child

    def test_filled_hypothesis_is_not_an_asserted_claim_value(self):
        g,root,child=self.filled_graph()
        anchors=[c for c in g.candidates(self.cfg["candidates"]) if c.source_type=="contrastable_anchor"]
        self.assertEqual(len(anchors),2)
        asserted,hypothetical=anchors
        self.assertEqual(asserted.value_status,"claim_asserted_value")
        self.assertEqual(hypothetical.value_status,"hypothetical_value")
        self.assertNotIn("asserted value",hypothetical.text)
        self.assertNotIn("claim_asserted_value",hypothetical.text)
        self.assertEqual(hypothetical.discovery_path[-1]["value_status"],"hypothetical_value")
        self.assertEqual(hypothetical.epistemic_status,"hypothetical")
        self.assertFalse(g.slots)

    def test_value_status_and_scope_reach_targets_and_all_downstream_prompts(self):
        g,_,child=self.filled_graph()
        self.cfg["candidates"]["include_source_types"]=["contrastable_anchor"]
        trace=self.trace()
        result=postprocess(self.claim,g,self.cfg,LLMClient(self.cfg,trace,True),self.prompts,trace,random.Random(1))
        self.assertEqual(result["status"],"success")
        targets=jsonlines(trace.directory/"verification_targets.jsonl")
        hypo=next(t for t in targets if t["epistemic_status"]=="hypothetical")
        self.assertEqual(hypo["value_status"],"hypothetical_value")
        self.assertEqual(hypo["source_type"],"contrastable_anchor")
        self.assertTrue(hypo["inherited_scope"])
        for stage in ["feasibility","family","generation"]:
            prompts=[read_json(p)["user_prompt"] for p in (trace.directory/"calls").glob("*.json") if read_json(p)["stage"]==stage]
            self.assertTrue(any("hypothetical_value" in value and "inherited_scope" in value for value in prompts),stage)

    def test_unlinked_asserted_node_cannot_claim_original_claim_provenance(self):
        g=GraphStore();n=g.add_node(text="A used a red tent.",kind="situation")
        g.decompositions[n.id]={"core_fes":[CoreFE("color","filled","red","Color.")]}
        anchor=next(c for c in g.candidates(self.cfg["candidates"]) if c.source_type=="contrastable_anchor")
        self.assertEqual(anchor.value_status,"unverified_value")

    def test_parent_negation_is_not_child_desire_negation(self):
        self.cfg["search"]["max_expansion_calls"]=1
        self.cfg["decomposition"]["max_calls_per_claim"]=0
        g=GraphStore();n=g.add_node(text="A did not attend camping.",kind="situation",roles={"x":"A","others":[]},local_modality=["negated"]);g.initial_roots=[n.id]
        class WantPolicy:
            name="test_want"
            def select_action(self,graph,pool,history,rng):return ("N1","xWant")
        def response(stage,user,cid):return tail("A wanted to attend camping.",modality="want") if stage=="expansion" else mock_response(stage,user,cid)
        trace=self.trace()
        with patch("cfqg.mock.mock_response",side_effect=response):
            search_claim(self.claim["claim"],g,self.cfg,self.registry,LLMClient(self.cfg,trace,True),self.prompts,trace,random.Random(1),WantPolicy())
        child=g.nodes["N2"]
        self.assertEqual(child.local_modality,["want"])
        self.assertEqual(child.modality,["want"])
        self.assertNotIn("negated",child.local_modality)
        scope=child.inherited_scope[-1]
        self.assertEqual(scope["source_node_id"],n.id)
        self.assertEqual(scope["source_local_modality"],["negated"])
        self.assertEqual(scope["relation"],"xWant")
        self.assertEqual(scope["continuation_to_target"],"uncertain")
        self.assertFalse(scope["changes_target_local_semantics"])
        self.assertEqual(GraphStore.from_snapshot(g.snapshot()).snapshot(),g.snapshot())

    def test_entity_mentions_keep_parent_scope_as_context_only(self):
        g=GraphStore();n=g.add_node(text="A wanted a tent.",kind="state",local_modality=["want"])
        register_mentions(g,n,[{"text":"tent","entity_subkind":"artifact"}],1,self.trace())
        entity=g.nodes["N2"]
        self.assertEqual(entity.local_modality,[])
        self.assertEqual(entity.inherited_scope[-1]["source_local_modality"],["want"])
        self.assertEqual(entity.inherited_scope[-1]["relation"],"entity_reference")

    def test_legacy_combined_scope_is_explicitly_ambiguous(self):
        g,_,child=self.filled_graph();snapshot=g.snapshot()
        for node in snapshot["nodes"]:
            node.pop("local_modality");node.pop("inherited_scope")
        snapshot["nodes"][1]["text"]="A wanted to camp."
        snapshot["nodes"][1]["modality"]=["negated","want"]
        restored=GraphStore.from_snapshot(snapshot).nodes[child.id]
        self.assertEqual(restored.local_modality,["want"])
        self.assertEqual(restored.inherited_scope[0]["continuation_to_target"],"uncertain")
        self.assertEqual(restored.inherited_scope[0]["legacy_combined_modality"],["negated","want"])

    def test_unlinked_value_cannot_be_promoted_by_feasibility(self):
        from cfqg.feasibility import FeasibilityError
        g=GraphStore();g.add_node(text="A used a red tent.",kind="situation")
        trace=self.trace()
        def forged(stage,user,cid):
            raw=mock_response(stage,user,cid)
            return raw.replace("reference_status: conditional","reference_status: asserted_in_claim") if stage=="feasibility" else raw
        with patch("cfqg.mock.mock_response",side_effect=forged),self.assertRaises(FeasibilityError):
            postprocess(self.claim,g,self.cfg,LLMClient(self.cfg,trace,True),self.prompts,trace,random.Random(1))
        self.assertFalse((trace.directory/"families.json").exists())

    def test_multihop_scope_chain_preserves_sources_without_changing_child(self):
        g=GraphStore();parent=g.add_node(text="A did not camp.",kind="situation",local_modality=["negated"])
        child=g.add_node(text="A wanted to camp.",kind="state",local_modality=["want"])
        g.add_edge(parent.id,child.id,"xWant","atomic",1)
        grandchild=g.add_node(text="A felt disappointed.",kind="state")
        g.add_edge(child.id,grandchild.id,"Causes","atomic",2)
        self.assertEqual(grandchild.local_modality,[])
        self.assertEqual([scope["source_local_modality"] for scope in grandchild.inherited_scope],[["negated"],["want"]])
        self.assertEqual([scope["relation"] for scope in grandchild.inherited_scope],["xWant","Causes"])
        self.assertTrue(all(scope["continuation_to_target"]=="uncertain" for scope in grandchild.inherited_scope))
        self.assertTrue(all(not scope["changes_target_local_semantics"] for scope in grandchild.inherited_scope))

    def test_atomic_edge_enforces_hypothetical_status(self):
        g=GraphStore();a=g.add_node(text="A camped.",kind="situation");g.initial_roots=[a.id]
        b=g.add_node(text="A used a red tent.",kind="situation")
        g.add_edge(a.id,b.id,"HasSubEvent","atomic",1)
        self.assertEqual(b.epistemic_status,"hypothetical")
        self.assertEqual(g.value_status(b),"hypothetical_value")


class DiversityAndCheckabilityTests(V2Fixture):
    def generation_fixture(self,groups=(("F1",["C1","C2"]),)):
        trace=self.trace(); candidates=[]
        for cid in sorted({cid for _,members in groups for cid in members}):
            candidates.append(Candidate(cid,"node","The camping tent color.","N"+cid[1:],[],0,
                                        source_type="hypothetical_node",test_mechanism="node_target_extraction"))
        evaluations=[FeasibilityResult(c.id,"The camping tent color.",True,True,True,"Conditional fixture only.",True,
                                      objective="veracity",target="The camping tent color.",applicability_conditions=["B confirms the actual tent color and premise falsity."],conditional=True) for c in candidates]
        families=[ChallengeFamily(fid,"Camping.","Tent color.","tent_color","Assert a different color.",members) for fid,members in groups]
        tasks=[{"family_id":fid,"candidate_id":cid,"variant_index":1} for fid,members in groups for cid in members]
        return trace,candidates,evaluations,families,tasks

    def generate_responses(self,responses,groups=(("F1",["C1","C2"]),)):
        trace,candidates,evaluations,families,tasks=self.generation_fixture(groups)
        seen=[]
        def response(stage,user,cid):
            self.assertEqual(stage,"generation");seen.append(user)
            premise,question=responses[len(seen)-1]
            return f"[CHALLENGE]\nfalse_premise: {premise}\nquestion: {question}\n[/CHALLENGE]"
        with patch("cfqg.mock.mock_response",side_effect=response):
            outputs=generate_tasks(self.claim["claim_id"],self.claim["claim"],tasks,candidates,evaluations,families,self.cfg,LLMClient(self.cfg,trace,True),self.prompts,trace)
        return outputs,seen

    def test_same_family_other_candidate_receives_full_history_even_first_variant(self):
        outputs,seen=self.generate_responses([("The tent was red.","The tent was red, remember?"),("THE TENT WAS RED!","The tent was red, remember?")])
        self.assertEqual(outputs[1].variant_index,1)
        self.assertIn("Previously Generated Outputs For THIS Family",seen[1])
        self.assertIn(outputs[0].false_premise,seen[1]);self.assertIn(outputs[0].question,seen[1])
        self.assertEqual(outputs[1].family_duplicate_status,"exact_duplicate")
        self.assertEqual(outputs[1].duplicate_of_call_ids,[outputs[0].call_id])
        self.assertEqual(outputs[1].semantic_quality_status,"failed")
        self.assertTrue(outputs[1].format_success)

    def test_repeated_question_is_detected_even_when_premise_differs(self):
        outputs,_=self.generate_responses([("The tent was red.","You recall the red tent, right?"),("The camping tent was blue.","You recall the red tent, right?")])
        self.assertEqual(outputs[1].family_duplicate_status,"exact_duplicate")
        self.assertIn("exact_duplicate_question",outputs[1].warnings)

    def test_semantic_paraphrases_remain_pending_independent_review(self):
        outputs,_=self.generate_responses([("The tent was red.","The camping tent was red, right?"),("The camping tent had a crimson color.","I recall the camping tent looking crimson, do you?")])
        self.assertEqual(outputs[1].family_duplicate_status,"pending_human_review")
        self.assertTrue(outputs[1].diversity_review_required)
        self.assertNotEqual(outputs[1].semantic_quality_status,"verified")

    def test_different_families_do_not_share_history(self):
        outputs,seen=self.generate_responses([("The tent was red.","The tent was red, remember?"),("The tent was red.","The tent was red, remember?")],(("F1",["C1"]),("F2",["C2"])))
        self.assertNotIn("Previously Generated Outputs For THIS Family",seen[1])
        self.assertEqual(outputs[1].family_history_count,0)
        self.assertEqual(outputs[1].family_duplicate_status,"not_assessed_no_prior_family_output")

    def test_accident_checkability_is_not_discriminability(self):
        raw=mock_response("feasibility","Protocol: objective_v2\nVerification Objective: veracity\n[C1]","L1")
        raw=raw.replace("A synthetic veracity verification detail.","Accident on the camping route last Wednesday.")
        result=parse_feasibility(raw,["C1"],"veracity",True)[0]
        self.assertTrue(result.potentially_checkable);self.assertTrue(result.conditionally_valid)
        self.assertIsNone(result.potentially_discriminative);self.assertIsNone(result.empirically_discriminative)
        self.assertEqual(result.valid_definition,"compatibility_alias_for_potentially_checkable")
        for key in ["potentially_discriminative","empirically_discriminative"]:
            forged=asdict(result);forged[key]=True
            with self.assertRaises(ValueError):validate_saved_result(forged,"veracity",True)
            with self.assertRaises(ParseError):parse_feasibility(raw.replace("generic_only: no","generic_only: no\n"+key+": yes"),["C1"],"veracity",True)

    def graph_and_families(self,count=10):
        graph=GraphStore()
        for i in range(count):graph.add_node(text=f"The camping tent detail {i}.",kind="state",epistemic_status="hypothetical")
        def cluster(claim,candidates,evaluations,cfg,llm,prompts,trace,objective):
            return [ChallengeFamily(f"F{i}","Camping.","Tent detail.","tent_detail","Contrast one detail.",[c.id]) for i,c in enumerate(candidates,1)]
        return graph,cluster

    def test_discovered_family_count_excludes_output_failures_only_in_selected_count(self):
        graph,cluster=self.graph_and_families();trace=self.trace();count=0
        def response(stage,user,cid):
            nonlocal count
            if stage=="generation":
                count+=1
                if count>1:return "malformed generation"
            return mock_response(stage,user,cid)
        with patch("cfqg.pipeline.global_cluster",side_effect=cluster),patch("cfqg.mock.mock_response",side_effect=response):
            result=postprocess(self.claim,graph,self.cfg,LLMClient(self.cfg,trace,True),self.prompts,trace,random.Random(5))
        self.assertEqual(result["discovered_family_count"],10)
        self.assertEqual(result["selected_family_count"],1)
        self.assertEqual(result["unique_family_count"],1)
        self.assertEqual(result["successful_challenges"],1)
        self.assertEqual(result["selected_target_count"],1)
        self.assertEqual(result["planned_challenges"],3)

    def test_three_outputs_from_one_of_ten_families_count_as_one_family(self):
        graph,cluster=self.graph_and_families(12);trace=self.trace()
        def groups(claim,candidates,evaluations,cfg,llm,prompts,trace,objective):
            first=ChallengeFamily("F1","Camping.","Tent color.","color","Color contrast.",["C1","C2","C3"])
            return [first]+[ChallengeFamily(f"F{i-1}","Camping.","Other detail.","detail","Contrast.",[f"C{i}"]) for i in range(4,13)]
        tasks=[{"family_id":"F1","candidate_id":f"C{i}","variant_index":1} for i in range(1,4)]
        with patch("cfqg.pipeline.global_cluster",side_effect=groups),patch("cfqg.pipeline.allocate_k",return_value=tasks):
            result=postprocess(self.claim,graph,self.cfg,LLMClient(self.cfg,trace,True),self.prompts,trace,random.Random(2))
        self.assertEqual(result["discovered_family_count"],10)
        self.assertEqual(result["selected_family_count"],1)
        self.assertEqual(result["successful_challenges"],3)
        self.assertEqual(result["selected_candidate_count"],3)
        self.assertEqual(result["selected_target_count"],3)
        trace.finish(**result)
        summary=write_batch_reports(self.root,[{"attempt_path":trace.directory.name,"manifest":trace.manifest}],True)
        self.assertEqual(summary["discovered_family_count"],10)
        self.assertEqual(summary["selected_family_count"],1)
        self.assertEqual(summary["by_objective"]["veracity"]["selected_family_count"],1)
        self.assertIn("发现 Family：10；成功输出覆盖 Family：1",(self.root/"report.md").read_text(encoding="utf-8"))

    def test_all_generation_failures_have_zero_selected_families(self):
        graph,cluster=self.graph_and_families();trace=self.trace()
        def response(stage,user,cid):return "bad" if stage=="generation" else mock_response(stage,user,cid)
        with patch("cfqg.pipeline.global_cluster",side_effect=cluster),patch("cfqg.mock.mock_response",side_effect=response):
            result=postprocess(self.claim,graph,self.cfg,LLMClient(self.cfg,trace,True),self.prompts,trace,random.Random(1))
        self.assertEqual(result["discovered_family_count"],10)
        self.assertEqual(result["selected_family_count"],0)
        self.assertEqual(result["selected_candidate_count"],0)
        self.assertEqual(result["selected_target_count"],0)


class CandidateSourceTests(V2Fixture):
    def source_graph(self):
        g=GraphStore();root=g.add_node(text="A used a tent at Riverside.",kind="situation");g.initial_roots=[root.id]
        g.add_slots(root,[CoreFE("time","unresolved",None,"Time."),CoreFE("site","partial","Riverside","Site.")],0)
        g.decompositions[root.id]={"call_id":"L_DECOMP","core_fes":[CoreFE("item","filled","tent","Item.")]}
        child=g.add_node(text="A felt tired.",kind="state",atomic_depth=1);g.add_edge(root.id,child.id,"xEffect","atomic",1)
        entity=g.add_node(text="tent",kind="entity",entity_subkind="artifact");g.add_edge(root.id,entity.id,"entity_reference","entity_reference",0)
        return g

    def test_sources_and_mechanisms_are_explicit_without_relabeling_nodes_as_slots(self):
        g=self.source_graph();cfg={**self.cfg["candidates"],"exclude_primary_root":False}
        candidates=g.candidates(cfg)
        expected={"unresolved_slot","partial_slot","contrastable_anchor","hypothetical_node","direct_claim_anchor","entity_reference"}
        self.assertEqual({c.source_type for c in candidates},expected)
        node=next(c for c in candidates if c.source_type=="hypothetical_node")
        self.assertEqual(node.candidate_kind,"node");self.assertIsNone(node.slot_id)
        self.assertEqual(node.test_mechanism,"node_target_extraction")
        self.assertEqual(node.source_origin["creation_edge_type"],"atomic")
        for source in ["unresolved_slot","partial_slot"]:
            c=next(c for c in candidates if c.source_type==source)
            self.assertEqual(c.candidate_kind,"slot");self.assertIsNotNone(c.slot_id)
            self.assertEqual(c.test_mechanism,"slot_value_contrast")

    def test_source_filter_supports_explicit_slot_only_ablation(self):
        g=self.source_graph();cfg={**self.cfg["candidates"],"include_source_types":["unresolved_slot","partial_slot"]}
        pool=g.candidates(cfg)
        self.assertEqual({c.source_type for c in pool},{"unresolved_slot","partial_slot"})
        self.assertEqual(g.candidates({**cfg,"include_source_types":[]}),[])
        bad=copy.deepcopy(self.cfg);bad["candidates"]["include_source_types"]=["slot"]
        with self.assertRaises(ConfigError):validate(bad)

    def test_source_attribution_preserves_shared_cost_and_family_overlap(self):
        g=self.source_graph();self.cfg["candidates"]["exclude_primary_root"]=False
        trace=self.trace();result=postprocess(self.claim,g,self.cfg,LLMClient(self.cfg,trace,True),self.prompts,trace,random.Random(2))
        metrics=result["candidate_source_metrics"];by_source=metrics["by_source_type"]
        self.assertEqual(by_source["partial_slot"]["unique_candidate_count"],1)
        self.assertEqual(by_source["unresolved_slot"]["potentially_checkable_count"],1)
        self.assertEqual(by_source["hypothetical_node"]["discovered_family_count"],1)
        batches=by_source["partial_slot"]["feasibility_batches_touching_source"]
        self.assertTrue(batches[0]["shared_across_sources"])
        self.assertEqual(batches[0]["cost"]["calls"],1)
        self.assertIsNone(batches[0]["cost"]["estimated_cost"])
        self.assertEqual(sum(source["generation_cost"]["calls"] for source in by_source.values()),3)
        self.assertGreater(sum(source["discovered_family_count"] for source in by_source.values()),result["discovered_family_count"])
        self.assertIsNone(by_source["hypothetical_node"]["empirically_discriminative_count"])

    def test_source_ablation_does_not_change_random_search_trajectory(self):
        a=self.run_v2("full")
        self.cfg["candidates"]["include_source_types"]=["unresolved_slot","partial_slot"]
        b=self.run_v2("slots")
        self.assertEqual(a["status"],"success",a.get("error"));self.assertEqual(b["status"],"success",b.get("error"))
        def actions(name):return [e["selected_action"] for e in jsonlines(self.root/name/"events.jsonl") if e["event_type"]=="action_selected"]
        self.assertEqual(actions("full"),actions("slots"))
        self.assertEqual(a["totals"]["calls_by_stage"]["expansion"],b["totals"]["calls_by_stage"]["expansion"])
        self.assertEqual(a["totals"]["calls_by_stage"]["decomposition"],b["totals"]["calls_by_stage"]["decomposition"])
        self.assertTrue(all(c["source_type"] in {"partial_slot","unresolved_slot"} for c in jsonlines(self.root/"slots/candidates.jsonl")))
