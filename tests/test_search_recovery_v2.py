import copy
import json
import random
from unittest.mock import patch
from cfqg.config import validate, ConfigError
from cfqg.policies import RandomPolicy
from cfqg.graph_store import GraphStore
from cfqg.pipeline import run_claim
from cfqg.candidate_pool import exact_evaluation_pool
from cfqg.search import search_claim
from cfqg.llm_client import LLMClient
from cfqg.mock import mock_response
from cfqg.recover import recover_postprocess
from cfqg.replay import reconstruct
from cfqg.utils import read_json
from _support import Fixture, ROOT
from test_objectives_targets import V2Fixture


class LegacyPolicyTests(Fixture):
    def test_T15_original_V1_golden_action_sequence(self):
        golden=read_json(ROOT/"tests/fixtures/v1_seed42_actions.json")
        m=run_claim(self.claim,self.cfg,self.root/"golden",golden["seed"],True)
        self.assertEqual(m["status"],"success",m.get("error"))
        events=[json.loads(x) for x in (self.root/"golden/events.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual([e["selected_action"] for e in events if e["event_type"]=="action_selected"],golden["actions"])

    def test_uniform_selector_preserves_rng_state_and_ignores_graph_history(self):
        old_rng,new_rng=random.Random(36),random.Random(36)
        for i in range(20):
            pool=[("N1","HasSubEvent"),("N2","xWant"),("N3","oReact")]
            self.assertEqual(RandomPolicy().select_action(None,pool,[i],new_rng),old_rng.choice(pool))
            self.assertEqual(new_rng.getstate(),old_rng.getstate())


class SearchRecoveryTests(V2Fixture):
    def test_budget_config_and_repeated_sampling_are_explicit(self):
        for budget in (3,6,9,12,18):
            self.cfg["search"]["max_expansion_calls"]=budget
            self.cfg["search"]["max_atomic_depth"]=3
            self.cfg["decomposition"]["max_calls_per_claim"]=30
            self.cfg["search"]["max_attempts_per_action"]=2
            validate(self.cfg)
        for field,value in [("max_attempts_per_action",0),("targets_per_expansion",2),("policy","bfs")]:
            cfg=copy.deepcopy(self.cfg); cfg["search"][field]=value
            with self.assertRaises(ConfigError): validate(cfg)

    def test_T11_T16_no_tail_and_failures_use_one_request_each(self):
        self.cfg["search"]["max_expansion_calls"]=18
        self.cfg["search"]["max_attempts_per_action"]=2
        self.cfg["decomposition"]["max_calls_per_claim"]=0
        counter=0
        def stub(stage,user,cid):
            nonlocal counter
            if stage=="expansion":
                counter+=1
                if counter%3==0: raise OSError("synthetic transport failure")
                if counter%3==1: return "[NO_EXPANSION]\nreason: unsupported for this node\n[/NO_EXPANSION]"
                return "broken format"
            return mock_response(stage,user,cid)
        with patch("cfqg.mock.mock_response",side_effect=stub): m=self.run_v2()
        self.assertEqual(m["totals"]["calls_by_stage"]["expansion"],18)
        state=reconstruct(self.root/"run",18)
        metrics=state["metrics"]
        self.assertEqual(metrics["attempted"],18)
        self.assertEqual(metrics["no_tail"],6)
        self.assertEqual(metrics["failed"],12)
        self.assertEqual(len(state["graph"]["nodes"]),1)
        self.assertTrue(all(h["call_id"] for h in state["action_history"]))
        self.assertLess(len(state["attempted_actions"]),18)
        self.assertTrue(all(x["count"]<=2 for x in state["action_attempt_counts"]))

    def test_multi_sampling_same_action_keeps_different_tails(self):
        self.cfg["search"].update(max_expansion_calls=2,max_attempts_per_action=2)
        self.cfg["decomposition"]["max_calls_per_claim"]=0
        g=GraphStore(); n=g.add_node(text="A went camping.",kind="situation",roles={"x":"A","others":[]});g.initial_roots=[n.id]
        class FirstPolicy:
            name="first_test_policy"
            def select_action(self,graph,legal_actions,history,rng): return legal_actions[0]
        from test_semantic_contracts import tail
        count=0
        def stub(stage,user,cid):
            nonlocal count
            if stage=="expansion":
                count+=1
                return tail("A pitched a tent." if count==1 else "A prepared a meal.",kind="situation",affected="none")
            return mock_response(stage,user,cid)
        trace=self.trace()
        with patch("cfqg.mock.mock_response",side_effect=stub):
            state,_=search_claim(self.claim["claim"],g,self.cfg,self.registry,LLMClient(self.cfg,trace,True),self.prompts,trace,random.Random(1),FirstPolicy())
        self.assertEqual(state["action_history"][0]["action"],state["action_history"][1]["action"])
        self.assertEqual([h["attempt_index"] for h in state["action_history"]],[1,2])
        self.assertEqual(len(g.nodes),3)
        self.assertEqual(state["metrics"]["accepted"],2)

    def test_T12_exact_duplicate_paths_survive_dedup(self):
        g=GraphStore(); root=g.add_node(text="A went camping.",kind="situation"); g.initial_roots=[root.id]
        for relation in ["xEffect","Causes"]:
            n=g.add_node(text="A was tired.",kind="state",epistemic_status="hypothetical",atomic_depth=1)
            g.add_edge(root.id,n.id,relation,"atomic",1)
        raw=g.candidates({"exclude_primary_root":True,"include_other_initial_roots":True})
        self.assertEqual(len(raw),2)
        self.assertEqual(g.nodes["N3"].duplicate_exact,["N2"])
        pooled=exact_evaluation_pool(raw)
        self.assertEqual(len(pooled),1)
        self.assertEqual(pooled[0].source_candidate_ids,["C1","C2"])
        self.assertEqual(len(pooled[0].provenance),2)
        self.assertEqual([p["path"][-1]["relation"] for p in pooled[0].provenance],["xEffect","Causes"])
        self.assertEqual(len(g.nodes),3)
        self.assertEqual(GraphStore.from_snapshot(g.snapshot()).snapshot(),g.snapshot())

    def test_initial_structural_context_is_visible_separately_from_creation_path(self):
        from cfqg.expand import expand_one
        from cfqg.llm_client import LLMResponse
        g=GraphStore(); a=g.add_node(text="A tried to visit B.",kind="situation",roles={"x":"A","others":["B"]},modality=["attempt"])
        b=g.add_node(text="B tried to visit A.",kind="situation",roles={"x":"B","others":["A"]},modality=["attempt"])
        g.initial_roots=[a.id,b.id];g.add_edge(a.id,b.id,"reciprocal","initial_structural",0);g.add_edge(a.id,b.id,"during","initial_structural",0)
        class Capture:
            def call(self,stage,system,user):
                self.user=user; return LLMResponse("[NO_EXPANSION]\nreason: no tail\n[/NO_EXPANSION]","L1")
        client=Capture();expand_one(self.claim["claim"],g,(a.id,"xWant"),self.registry,client,self.prompts)
        self.assertIn("reciprocal",client.user);self.assertIn("during",client.user);self.assertIn("attempt",client.user)
        self.assertEqual(len(g.path(a.id)),1)
        self.assertEqual(len(g.claim_context_relations()),2)

    def test_T17_family_failure_reuses_all_evaluations_and_search(self):
        self.cfg["feasibility"]["use_cache"]=False
        def bad_family(stage,user,cid): return "malformed family" if stage=="family" else mock_response(stage,user,cid)
        with patch("cfqg.mock.mock_response",side_effect=bad_family): failed=self.run_v2()
        self.assertEqual(failed["status"],"failed")
        original=(self.root/"run/run_manifest.json").read_bytes()
        graph=(self.root/"run/graph_final.json").read_bytes()
        recovered=recover_postprocess(self.root/"run",self.cfg,self.root/"recovered",True)
        self.assertEqual(recovered["status"],"success",recovered.get("error"))
        self.assertNotIn("expansion",recovered["totals"]["calls_by_stage"])
        self.assertNotIn("feasibility",recovered["totals"]["calls_by_stage"])
        self.assertEqual(recovered["totals"]["calls_by_stage"],{"family":1,"generation":3})
        self.assertEqual(recovered["historical_attempt_totals"],failed["totals"])
        self.assertEqual(recovered["historical_search_totals"]["calls_by_stage"]["expansion"],12)
        self.assertEqual(original,(self.root/"run/run_manifest.json").read_bytes())
        self.assertEqual(graph,(self.root/"run/graph_final.json").read_bytes())
        with self.assertRaises(ValueError): recover_postprocess(self.root/"run",self.cfg,self.root/"recovered",True)

    def test_T17_failed_feasibility_batch_only_retries_missing_results(self):
        self.cfg["feasibility"].update(use_cache=False,batch_size=2)
        batches=0
        def bad_batch(stage,user,cid):
            nonlocal batches
            if stage=="feasibility":
                batches+=1
                if batches==2: return "malformed evaluation"
            return mock_response(stage,user,cid)
        with patch("cfqg.mock.mock_response",side_effect=bad_batch): failed=self.run_v2()
        self.assertEqual(failed["status"],"failed")
        self.assertGreater(batches,2)
        recovered=recover_postprocess(self.root/"run",self.cfg,self.root/"recovered",True)
        self.assertEqual(recovered["status"],"success",recovered.get("error"))
        self.assertEqual(recovered["totals"]["calls_by_stage"]["feasibility"],1)
        self.assertNotIn("expansion",recovered["totals"]["calls_by_stage"])
        changed=copy.deepcopy(self.cfg);changed["llm_sampling"]["family_temperature"]=0.5
        with self.assertRaises(ValueError): recover_postprocess(self.root/"run",changed,self.root/"wrong",True)

    def test_modal_scope_remains_on_hypothetical_descendant(self):
        from test_semantic_contracts import tail
        self.cfg["search"]["max_expansion_calls"]=1
        self.cfg["decomposition"]["max_calls_per_claim"]=0
        g=GraphStore();n=g.add_node(text="A tried to visit B.",kind="situation",roles={"x":"A","others":["B"]},modality=["attempt","reported"]);g.initial_roots=[n.id]
        trace=self.trace()
        def stub(stage,user,cid):return tail("A felt disappointed.",affected="A") if stage=="expansion" else mock_response(stage,user,cid)
        class ReactPolicy:
            name="react_test"
            def select_action(self,graph,pool,history,rng):return ("N1","xReact")
        with patch("cfqg.mock.mock_response",side_effect=stub):
            search_claim(self.claim["claim"],g,self.cfg,self.registry,LLMClient(self.cfg,trace,True),self.prompts,trace,random.Random(1),ReactPolicy())
        child=g.nodes["N2"]
        self.assertEqual(child.epistemic_status,"hypothetical")
        self.assertEqual(child.local_modality,[])
        self.assertEqual(child.modality,[])
        self.assertEqual(set(child.inherited_scope[-1]["source_local_modality"]),{"attempt","reported"})
        self.assertEqual(child.inherited_scope[-1]["continuation_to_target"],"uncertain")
        candidate=next(c for c in g.candidates(self.cfg["candidates"]) if c.source_node_id==child.id)
        self.assertEqual(candidate.local_modality,[])
        self.assertEqual(candidate.inherited_scope,child.inherited_scope)

    def test_repeated_recovery_records_full_cost_lineage(self):
        self.cfg["feasibility"]["use_cache"]=False
        def bad_family(stage,user,cid):return "bad family" if stage=="family" else mock_response(stage,user,cid)
        with patch("cfqg.mock.mock_response",side_effect=bad_family):
            first=self.run_v2()
            second=recover_postprocess(self.root/"run",self.cfg,self.root/"second",True)
        self.assertEqual(second["status"],"failed")
        third=recover_postprocess(self.root/"second",self.cfg,self.root/"third",True)
        self.assertEqual(third["status"],"success",third.get("error"))
        self.assertEqual(third["cumulative_lineage_totals"]["calls"],first["totals"]["calls"]+second["totals"]["calls"]+third["totals"]["calls"])
        self.assertEqual(third["cumulative_lineage_totals"]["calls_by_stage"]["expansion"],12)
