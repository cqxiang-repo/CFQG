import copy
import json
import random
from unittest.mock import patch
from cfqg.config import load_config, validate
from cfqg.dataset import load_claims
from cfqg.graph_store import GraphStore
from cfqg.pipeline import run_claim, postprocess
from cfqg.prompts import PromptLibrary
from cfqg.registry import Registry
from cfqg.logging import TraceRecorder
from cfqg.parsers import parse_feasibility, ParseError
from cfqg.llm_client import LLMClient
from cfqg.mock import mock_response
from cfqg.schema import CoreFE
from cfqg.challenge_checks import check_challenge
from cfqg.replay import replay_prefix
from cfqg.utils import read_json, write_json
from _support import Fixture, ROOT


class V2Fixture(Fixture):
    def setUp(self):
        super().setUp()
        previous=self.cfg
        self.cfg=copy.deepcopy(load_config(ROOT / "config.example.json"))
        for key in ["api","model"]: self.cfg[key]=previous[key]
        self.cfg["logging"]["console_progress"]=False
        self.cfg["feasibility"]["cache_path"]=str(self.root / "cache")
        self.registry=Registry(ROOT / self.cfg["registry_path"])
        self.prompts=PromptLibrary(ROOT / self.cfg["prompts_path"])
        self.claim={"claim_id":"CAMP","claim":"I went camping last Wednesday.","verification_objective":"veracity","hidden_story":"HIDDEN_PRIVATE_FACT_NEVER_SEND"}

    def run_v2(self,name="run",record=None):
        return run_claim(record or self.claim,self.cfg,self.root/name,42,mock=True)


class ObjectiveTargetTests(V2Fixture):
    def test_T01_T02_both_objectives_complete_and_never_leak_hidden_story(self):
        for objective,text in [("identity","We went camping together."),("veracity","I went camping last Wednesday.")]:
            record={**self.claim,"claim":text,"verification_objective":objective}
            m=self.run_v2(objective,record)
            self.assertEqual(m["status"],"success",m.get("error"))
            self.assertEqual(m["verification_objective"],objective)
            self.assertEqual(m["totals"]["calls_by_stage"]["expansion"],12)
            targets=[json.loads(x) for x in (self.root/objective/"verification_targets.jsonl").read_text().splitlines()]
            self.assertTrue(targets)
            self.assertTrue(all(t["objective"]==objective and t["source_path"] and t["applicability_conditions"] for t in targets))
            for p in (self.root/objective/"calls").glob("*.json"):
                call=read_json(p)
                self.assertNotIn("HIDDEN_PRIVATE_FACT_NEVER_SEND",call.get("user_prompt","")+call.get("system_prompt",""))
            if objective == "veracity":
                replay=replay_prefix(self.root/objective,3,self.cfg,self.root/"prefix",True,True)
                self.assertEqual(replay["status"],"success")
                self.assertEqual(read_json(self.root/"prefix/run_manifest.json")["verification_objective"],"veracity")

    def test_T13_objective_cache_separation_and_same_input_cache_hit(self):
        a=self.run_v2("one",{**self.claim,"verification_objective":"identity"})
        b=self.run_v2("two")
        c=self.run_v2("three")
        self.assertEqual(a["status"],"success",a.get("error"))
        self.assertEqual(b["status"],"success",b.get("error"))
        self.assertGreater(b["totals"]["calls_by_stage"].get("feasibility",0),0)
        self.assertNotIn("feasibility",c["totals"]["calls_by_stage"])

    def test_explicit_objective_and_config_default_are_required(self):
        p=self.root/"claims.json"; write_json(p,[{"claim":"A went camping."}])
        with self.assertRaises(ValueError): load_claims(p)
        self.assertEqual(load_claims(p,default_objective="veracity")[0]["objective_source"],"explicit_config_default")
        write_json(p,[{"claim":"A went camping.","verification_objective":"other"}])
        with self.assertRaises(ValueError): load_claims(p,default_objective="identity")
        self.cfg["dataset"].pop("default_verification_objective")
        with self.assertRaises(ValueError): self.run_v2(record={"claim_id":"x","claim":"A went camping."})

    def test_T06_filled_school_anchor_is_not_unknown_slot(self):
        g=GraphStore(); n=g.add_node(text="A and B were classmates at Riverside Primary School.",kind="situation")
        g.initial_roots=[n.id]
        g.add_slots(n,[CoreFE("shared_school","filled","Riverside Primary School","Their shared school.")],0)
        g.decompositions[n.id]={"core_fes":[CoreFE("shared_school","filled","Riverside Primary School","Their shared school.")]}
        self.assertFalse(g.slots)
        anchors=g.candidates(self.cfg["candidates"])
        self.assertEqual(anchors[0].candidate_kind,"contrastable_anchor")
        self.assertEqual(anchors[0].anchor_value,"Riverside Primary School")

    def test_root_only_explicit_direct_target_policy(self):
        g=GraphStore(); n=g.add_node(text="A went camping.",kind="situation"); g.initial_roots=[n.id]
        self.assertEqual(g.candidates(self.cfg["candidates"])[0].candidate_kind,"direct_claim_anchor")
        options={**self.cfg["candidates"],"direct_claim_targets":False}
        self.assertEqual(g.candidates(options),[])

    def test_T14_route_false_premise_is_conditional_not_verified(self):
        raw=mock_response("feasibility","Protocol: objective_v2\nVerification Objective: veracity\n[C1]","L1")
        raw=raw.replace("A synthetic veracity verification detail.","Road conditions on the camping route last Wednesday.")
        raw=raw.replace("B must confirm the selected detail and that the hypothetical premise is false","B confirms route and date, can establish actual road conditions, and confirms the proposed accident was false")
        e=parse_feasibility(raw,["C1"],"veracity",True)[0]
        self.assertTrue(e.valid)
        self.assertTrue(e.conditional)
        self.assertEqual(e.reference_status,"conditional")
        self.assertIn("route",e.applicability_conditions[0])
        with self.assertRaises(ParseError): parse_feasibility(raw,["C1"],"identity",True)
        with self.assertRaises(ParseError): parse_feasibility(raw.replace("reference_status: conditional","reference_status: verified"),["C1"],"veracity",True)
        with self.assertRaises(ParseError): parse_feasibility(raw.replace(json.dumps(e.applicability_conditions),"[]"),["C1"],"veracity",True)

    def test_T18_single_family_is_never_reported_as_three_directions(self):
        m=self.run_v2()
        self.assertEqual(m["status"],"success",m.get("error"))
        self.assertEqual(m["successful_challenges"],3)
        self.assertEqual(m["unique_family_count"],1)
        self.assertEqual(m["semantic_verified_challenges"],0)
        challenges=[json.loads(x) for x in (self.root/"run/challenges.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertTrue(all(c["format_success"] and c["verified_false_in_scenario"] is None and c["semantic_quality_status"]!="verified" for c in challenges))
        self.cfg["generation"]["allocation_mode"]="distinct_families"
        m=self.run_v2("distinct")
        self.assertEqual(m["planned_challenges"],1)

    def test_semantic_checks_do_not_certify_format_success(self):
        wrong=check_challenge("The violin was broken.","Your violin was broken, wasn't it?","Road traffic conditions on the highway.")
        self.assertIs(wrong["target_alignment_pass"],False)
        self.assertEqual(wrong["semantic_quality_status"],"failed")
        multiple=check_challenge("The car was red; the brakes were broken.","Do you remember the car?","The car.")
        self.assertIs(multiple["single_false_premise_pass"],False)
        unknown=check_challenge("The tent was red.","The tent was red, remember?","The tent color.")
        self.assertIsNone(unknown["verified_false_in_scenario"])
        self.assertNotEqual(unknown["semantic_quality_status"],"verified")

    def test_generic_trivia_is_not_a_valid_claim_specific_target(self):
        raw=mock_response("feasibility","Protocol: objective_v2\nVerification Objective: veracity\n[C1]","L1")
        e=parse_feasibility(raw.replace("generic_only: no","generic_only: yes"),["C1"],"veracity",True)[0]
        self.assertFalse(e.valid)

    def test_explicit_migration_preserves_credentials_and_settings(self):
        from cfqg.migrate import migrate_config
        original={k:v for k,v in self.cfg.items() if not k.startswith("_")}
        original.pop("protocol_version")
        path=self.root/"config.json";write_json(path,original)
        before=path.read_bytes()
        result=migrate_config(path,"objective_v2",ROOT)
        migrated=read_json(path)
        self.assertEqual(migrated["api"],original["api"])
        self.assertEqual(migrated["model"],original["model"])
        self.assertEqual(migrated["search"]["max_expansion_calls"],12)
        self.assertEqual(__import__("pathlib").Path(result["backup"]).read_bytes(),before)
        migrate_config(path,"legacy_v1",ROOT)
        self.assertEqual(__import__("pathlib").Path(result["backup"]).read_bytes(),before)
        self.assertEqual(read_json(path)["prompts_path"],"prompts/legacy_v1")

    def test_config_requires_explicit_protocol_and_matching_assets(self):
        from cfqg.config import ConfigError, validate_assets
        bad=copy.deepcopy(self.cfg);bad.pop("protocol_version")
        with self.assertRaises(ConfigError):validate(bad)
        with self.assertRaises(ConfigError):validate_assets(self.cfg,Registry(ROOT/"config/atomic_registry_legacy_v1.json"),self.prompts)

    def test_input_examples_have_explicit_objectives(self):
        records=load_claims(ROOT/"examples/claims_dual_objective.jsonl")
        self.assertEqual(len(records),8)
        self.assertEqual({r["verification_objective"] for r in records},{"identity","veracity"})
