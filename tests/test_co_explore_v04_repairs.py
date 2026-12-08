"""Regressions for semantic grounding, provenance, failures, and realized FE values."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from cfqg.co_explore_v04 import Config, SemanticRun, run
from cfqg.co_explore_v04.cli import main
from cfqg.co_explore_v04.fgd import LocalFGD
from cfqg.co_explore_v04.model import provider_transport
from cfqg.co_explore_v04.mock import MockTransport
from cfqg.co_explore_v04.schema import Budget, FGDConfig
from cfqg.co_explore_v04.semantic import EPISODE
from cfqg.llm_client import LLMError
from test_co_explore_v04_phase1 import Scripted, node, room


def episode(text, basis, condition=None, others=None):
    return dict(text=text, x="A", others=others or [], basis=basis, condition=condition,
                grounding="conditional_hypothesis" if condition else "claim_conditioned")


def session(claim, *answers, config=None, local=None):
    return SemanticRun(claim, config or Config(), transport=Scripted(*answers), local=local, output_dir=None)


class Repairs(unittest.TestCase):
    def test_real_misplaced_episode_fields_recover_root_and_preserve_evidence(self):
        raw = (
            '{"text": "A is B\'s elementary school classmate.", "kind": "state", "x": "B", '
            '"others": ["A"], "episodes": [], "grounding": "claim_conditioned", "condition": null}'
        )
        with TemporaryDirectory() as work:
            st = run("我是你的小学同学。", output_dir=work, transport=Scripted(raw))
            self.assertEqual((st.status, st.analysis_status), ("completed", "ok"))
            root = st.graph.nodes["N0"]
            self.assertEqual((root.text, root.kind, root.x, root.others),
                             ("A is B's elementary school classmate.", "state", "B", ("A",)))
            self.assertEqual(set(st.graph.nodes), {"N0"})
            self.assertFalse(st.graph.edges)
            self.assertEqual(st.actions[0]["status"], "empty")
            self.assertEqual(st.calls.usage["model_calls"], 1)
            request = next(Path(work).rglob("llm_calls.jsonl"))
            call = json.loads(request.read_text(encoding="utf-8"))
            events = [json.loads(line) for line in request.with_name("trace.jsonl").read_text(
                encoding="utf-8").splitlines()]
            warning, = [row["payload"] for row in events if row["event"] == "analysis_normalization_warning"]
            self.assertEqual(warning["removed_root_fields"], ["condition", "grounding"])
            self.assertEqual(warning["call_id"], call["call_id"])
            self.assertEqual(call["response"], raw)

    def test_clean_empty_analysis_can_try_one_explicit_grounding(self):
        draft = dict(node("A shares a studio with B.", "state", x="B", others=["A"]), episodes=[])
        st = session(draft["text"], draft, {"candidates": []})
        with patch.object(st.trace, "event", wraps=st.trace.event) as trace:
            self.assertTrue(st.initialize())
            self.assertEqual(st.calls.usage["model_calls"], 1)
            self.assertNotIn("analysis_normalization_warning", [call.args[0] for call in trace.call_args_list])
        self.assertEqual(st.ground_state("N0")["status"], "empty")
        self.assertEqual(st.ground_state("N0")["status"], "already_completed")
        self.assertEqual(st.calls.usage["model_calls"], 2)
        self.assertEqual(st.calls.usage["retry_calls"], 0)
        self.assertFalse(st.graph.edges)

    def test_misplaced_metadata_does_not_become_a_fact_or_hide_bad_candidates(self):
        claim = "A shares a studio with B."
        valid = episode("A and B arrange equipment together.", "They share work space.",
                        "They schedule a joint setup.", ["B"])
        draft = dict(node(claim, "state", others=["B"]), basis="A paid a secret deposit of 9999 dollars.",
                     grounding="claim_conditioned", condition="A bought the studio.",
                     episodes=[{"text": "A paid 9999 dollars."}, valid])
        st = run(claim, output_dir=None, transport=Scripted(draft))
        self.assertEqual(st.graph.nodes["N0"].text, claim)
        edge, = st.graph.edges.values()
        self.assertEqual((edge["basis"], edge["condition"]), (valid["basis"], valid["condition"]))
        self.assertEqual(set(st.graph.nodes), {"N0", "N1"})
        self.assertEqual(st.actions[0]["rejected"][0]["code"], "candidate_schema")
        self.assertEqual(st.actions[0]["candidates"][0]["index"], 1)
        self.assertNotIn("9999", json.dumps(st.graph.export()))

    def test_root_validation_stays_strict_after_normalization(self):
        claim = "我不是你的同事。"
        right = node("A is not B's colleague.", "state", x="B", others=["A"])
        for raw in (dict(right, unknown=True), dict(right, kind=42),
                    {key: value for key, value in right.items() if key != "x"},
                    dict(right, others=["B"]), dict(right, text="A has no colleague here."),
                    dict(right, text="A is B's colleague.")):
            with self.subTest(response=raw):
                cfg = Config(budget=Budget(max_format_retries=0))
                st = run(claim, cfg, output_dir=None, transport=Scripted(dict(raw, grounding="claim_conditioned")))
                self.assertEqual((st.status, st.analysis_status), ("analysis_failed", "format_invalid"))
                self.assertFalse(st.graph.nodes)

    def test_unseen_states_support_varied_concrete_activities_or_no_episode(self):
        table = [
            ("A and B previously worked for the same employer.",
             episode("A and B carried out work in the same organization.",
                     "They had the same employer.", others=["B"])),
            ("A and B previously lived in adjacent homes.",
             episode("A and B occasionally helped maintain a shared entrance.",
                     "Adjacent homes may share facilities.", "Their homes had a common entrance.", ["B"])),
            ("A is a co-owner of the workshop.",
             episode("A consulted the workshop maintenance log.",
                     "A co-owner could have access to maintenance material.", "A participated in maintenance.")),
            ("A knows B.", None),
            ("A is tall.", None),
        ]
        for claim, proposed in table:
            with self.subTest(claim=claim):
                answer = dict(node(claim, "state", others=["B"] if " B" in claim else []),
                              episodes=[proposed] if proposed else [])
                s = run(claim, transport=Scripted(answer), output_dir=None)
                self.assertEqual(s.graph.nodes["N0"].text, claim)
                self.assertEqual(s.graph.nodes["N0"].kind, "state")
                self.assertEqual(s.calls.usage["model_calls"], 1)
                self.assertEqual(len(s.graph.nodes), 2 if proposed else 1)
                if proposed:
                    n = s.graph.nodes["N1"]
                    self.assertEqual(n.epistemic_status, proposed["grounding"])
                    self.assertEqual(n.depth, 0)
                    self.assertEqual(s.graph.edges["E1"].get("condition"), proposed["condition"])
                    self.assertEqual(s.graph.edges["E1"]["basis"], proposed["basis"])

    def test_qualified_root_does_not_license_direct_positive_episodes(self):
        examples = [
            ("我不是你小学同学。", "A and B were not elementary school classmates."),
            ("我可能曾经是你邻居。", "A might previously have lived near B."),
        ]
        items = [episode("A and B used a shared entrance.", "They may have used a common space.", others=["B"]),
                 episode("A and B spoke by the building entrance.", "Nearby residents could meet.",
                         "A and B actually lived nearby and met at the entrance.", ["B"])]
        for claim, text in examples:
            with self.subTest(claim=claim):
                st = run(claim, transport=Scripted(dict(node(text, "state", others=["B"]), episodes=items)), output_dir=None)
                self.assertEqual(st.graph.nodes["N0"].text, text)
                self.assertEqual(st.actions[0]["rejected"][0]["code"], "qualified_state")
                self.assertEqual(st.graph.nodes["N1"].epistemic_status, "conditional_hypothesis")
        heard = run("我只是听说你们以前是同学。", output_dir=None, transport=Scripted(
            dict(node("A only heard that B and an unnamed person shared a class.", others=["B"]), episodes=items)))
        self.assertEqual(heard.graph.nodes["N0"].kind, "situation")
        self.assertEqual(len(heard.graph.nodes), 1)

    def test_omitted_polarity_or_modality_rejected_at_analysis(self):
        for claim in ("我不是你同事。", "我可能曾是你同事。"):
            with self.subTest(claim=claim):
                s = run(claim, Config(budget=Budget(max_format_retries=0)), output_dir=None,
                        transport=Scripted(node("A and B were coworkers.", "state", others=["B"])))
                self.assertEqual(s.status, "analysis_failed")
                self.assertFalse(s.graph.nodes)

    def test_inline_schema_defects_do_not_sink_root_and_on_demand_recovers(self):
        claim = "A had access to a volunteer facility."
        source = node(claim, "state")
        suggested = episode("A signed out shared resources.", "Resource access could be tracked.",
                            "The facility used a checkout log.")
        s = session(claim, dict(source, episodes=[{"text": "broken"}]), {"candidates": [suggested]})
        self.assertTrue(s.initialize())
        self.assertEqual(s.actions[0]["status"], "format_invalid_candidates")
        self.assertEqual(s.ground_state("N0")["status"], "ok")
        self.assertEqual(s.ground_state("N0")["status"], "already_completed")
        self.assertEqual(s.calls.usage["model_calls"], 2)

    def test_grounding_a_descendant_state_is_on_demand_and_carries_hypothesis(self):
        state = node("A had access to the supply cabinet afterward.", "state")
        proposal = episode("A took inventory of the supplies.", "Access enables checking the available items.")
        s = session(room()["text"], room(), {"candidates": [state]}, {"candidates": [proposal]},
                    {"candidates": [node("A checked the labels on the containers.")]})
        s.initialize()
        n1 = s.expand("N0", "Causes")["added"][0]
        self.assertEqual(len(s.transport.calls), 2)
        n2 = s.ground_state(n1)["added"][0]
        self.assertEqual(s.graph.nodes[n2].depth, s.graph.nodes[n1].depth)
        self.assertEqual(s.graph.nodes[n2].epistemic_status, "conditional_hypothesis")
        self.assertIn("Source state holds", s.get_local_context(n2))
        n3 = s.expand(n2, "HasSubEvent")["added"][0]
        self.assertEqual(s.graph.nodes[n3].depth, 2)
        self.assertEqual(s.graph.nodes[n3].context, s.graph.nodes[n2].context)
        self.assertEqual(s.ground_state(n2)["status"], "head_kind")

    def test_same_tail_multiple_parents_duplicate_and_depth_shortcut(self):
        first = node("A set up tabletop stations.")
        second = node("A scheduled presentations.")
        shared = node("A printed station instructions.")
        leaf = node("A took the pages out of the tray.")
        config = Config(max_depth=3, budget=Budget(max_model_calls=7, max_expansions=6))
        s = session(room()["text"], room(), {"candidates": [first, second]}, {"candidates": [shared]},
                    {"candidates": [shared, shared]}, {"candidates": [leaf]},
                    {"candidates": [first]}, {"candidates": [shared]}, config=config)
        s.initialize()
        a, b = s.expand("N0", "HasSubEvent")["added"]
        tail = s.expand(a, "HasSubEvent")["added"][0]
        step = s.trace.step
        alternate = s.expand(b, "HasSubEvent")
        self.assertEqual(alternate["added"], [])
        self.assertEqual(alternate["candidates"][0]["status"], "node_reused_edge_added")
        self.assertEqual(alternate["rejected"][0]["code"], "duplicate_edge")
        self.assertEqual(s.get_new_semantic_items(step)["edges"][0]["tail"], tail)
        self.assertIn(a, s.get_local_context(tail))
        descendant = s.expand(tail, "HasSubEvent")["added"][0]
        self.assertEqual(s.get_legal_relations(descendant), [])
        cycle = s.expand(tail, "Causes")
        self.assertEqual(cycle["rejected"][0]["code"], "cycle_rejected")
        shortcut = s.expand("N0", "isAfter")
        self.assertEqual(shortcut["added"], [])
        self.assertEqual(s.graph.nodes[tail].depth, 1)
        self.assertEqual(s.graph.nodes[descendant].depth, 2)
        self.assertIn("isAfter", s.get_local_context(tail))
        self.assertIn("HasSubEvent", s.get_legal_relations(descendant))

    def test_incompatible_hypotheses_roles_and_modality_are_distinct(self):
        root = node("A had access to a volunteer facility.", "state")
        text = "A used a shared tool."
        first = episode(text, "Shared tools may be available.", "The activity called for the tool.")
        second = episode(text, "Shared tools may be available.", "A borrowed it for another task.")
        s = session(root["text"], dict(root, episodes=[first, second]), {"candidates": [
            node("A handled a case with B.", others=["B"]),
            node("A handled a case with B.", x="B", others=["A"]),
            node("A possibly handled a case with B.", others=["B"]),
        ]})
        s.initialize()
        self.assertEqual(s.actions[0]["candidates"][1]["status"], "conflicting_candidate")
        self.assertNotEqual(s.graph.nodes["N1"].context, s.graph.nodes["N2"].context)
        result = s.expand("N1", "HasSubEvent")
        self.assertEqual(len(result["added"]), 3)
        self.assertEqual(result["candidates"][1]["status"], "conflicting_candidate")
        self.assertEqual({s.graph.nodes[n].context for n in result["added"]}, {s.graph.nodes["N1"].context})

    def test_technical_failures_terminal_and_other_direction_still_executes(self):
        with TemporaryDirectory() as output:
            st = run(room()["text"], transport=Scripted(room(), LLMError("timeout"), LLMError("timeout again"),
                     {"candidates": [node("A tried an alternative arrangement.")]}), output_dir=output,
                     actions=[("N0", "HasSubEvent"), ("N0", "HasSubEvent"), ("N0", "Causes")])
            self.assertEqual(st.status, "partial_error")
            self.assertEqual([a["status"] for a in st.actions],
                             ["transport_error", "transport_error", "attempts_exhausted", "ok"])
            self.assertEqual(st.snapshot()["usage"]["expansions"], 1)
            self.assertEqual(st.calls.usage["model_calls"], 4)
            calls = [json.loads(x) for x in next(Path(output).rglob("llm_calls.jsonl")).read_text(encoding="utf-8").splitlines()]
            self.assertEqual(calls[2]["logical_call_id"], calls[1]["call_id"])
            self.assertGreater(calls[1]["total_tokens"], 0)

    def test_technical_retry_success_and_valid_empty_are_terminal(self):
        s = run(room()["text"], output_dir=None, transport=Scripted(room(), LLMError("timeout"), {"candidates": []}),
                actions=[("N0", "Causes"), ("N0", "Causes")])
        self.assertEqual(s.status, "completed")
        self.assertEqual([a["status"] for a in s.actions], ["transport_error", "empty", "already_completed"])
        self.assertEqual(s.calls.usage["retry_calls"], 1)

    def test_format_failure_can_be_retried_without_false_semantic_completion(self):
        limits = Config(budget=Budget(max_format_retries=0))
        s = session(room()["text"], room(), {"candidates": [{"text": "A did work."}]},
                    {"candidates": []}, config=limits)
        s.initialize()
        self.assertEqual(s.expand("N0", "Causes")["status"], "format_invalid_candidates")
        self.assertEqual(s.snapshot()["usage"]["expansions"], 0)
        self.assertEqual(s.expand("N0", "Causes")["status"], "empty")
        s.finish()
        self.assertEqual(s.status, "completed")

    def test_budget_refused_attempt_is_not_cached_as_completed(self):
        cfg = Config(budget=Budget(max_model_calls=2, max_format_retries=1))
        s = run(room()["text"], cfg, output_dir=None, transport=Scripted(room(), "bad JSON"),
                actions=[("N0", "Causes"), ("N0", "HasSubEvent")])
        self.assertEqual(s.status, "budget_exhausted")
        self.assertEqual(s.snapshot()["usage"]["expansions"], 0)
        self.assertEqual(s.snapshot()["usage"]["attempted_expansions"], 1)
        self.assertEqual(s.actions[1]["call_ids"], [])

    def test_cli_nonzero_for_invalid_or_technical_action(self):
        with TemporaryDirectory() as work, patch("builtins.print"):
            out = Path(work) / "actions.json"
            out.write_text(json.dumps([["N0", "HasSubEvent"]]), encoding="utf-8")
            args = ["--claim", room()["text"], "--mock", "--output-dir", work, "--actions-file", str(out)]
            for mock, status in [(Scripted(room(), LLMError("timeout"), LLMError("timeout")), "partial_error"),
                                 (Scripted(node("A held a key.", "state")), "completed_with_invalid_actions")]:
                with patch("cfqg.co_explore_v04.cli.MockTransport", return_value=mock):
                    self.assertEqual(main(args), 1)
                self.assertIn(status, {json.loads(p.read_text(encoding="utf-8"))["status"]
                                       for p in Path(work).rglob("semantic_run.json")})

    def test_fgd_literal_values_priority_truncation_and_unknown(self):
        text = "A rented the equipment."
        hit = SimpleNamespace(name="Rent", trigger="rented", offset=2,
                              values=(("ZOwner", "A"), ("ZProperty", "the equipment"),
                                      ("Fee", "invented amount")))
        second = SimpleNamespace(name="Activity", trigger=None, offset=None, values=())
        parser = Mock(return_value=[hit, second])
        defs = {"Rent": {"Agent": ("Core", "unfilled"), "Fee": ("Core", "bad value"),
                         "ZOwner": ("Core", "owner"), "ZProperty": ("Peripheral", "equipment")},
                "Activity": {"Party": ("Core", "unknown")}}
        local = LocalFGD(parser, defs.__getitem__, version="values")
        small = local.extract(text, 2)
        self.assertEqual(small["truncated_count"], 3)
        self.assertEqual([(x["fe"], x["value"]) for x in small["slots"]],
                         [("ZOwner", "A"), ("ZProperty", "the equipment")])
        complete = local.extract(text, 5)
        fills = {x["fe"]: x["fill_status"] for x in complete["slots"]}
        self.assertEqual(fills, {"ZOwner": "filled", "ZProperty": "filled", "Agent": "unfilled",
                                 "Fee": "unknown", "Party": "unknown"})
        self.assertEqual(complete["frames"][0]["values"][2]["text"], "invented amount")

    def test_fgd_on_demand_save_and_cross_context_cache(self):
        parser = Mock(return_value=[SimpleNamespace(name="Motion", trigger="used", offset=2, values=(("Actor", "A"),))])
        local = LocalFGD(parser, lambda name: {"Actor": ("Core", "long lexical definition")}, version="fake")
        base = node("A had access to supplies.", "state")
        a = episode("A used a shared tool.", "Access may entail tool handling.", "The tool was needed.")
        b = episode("A used a shared tool.", "Access could lead to borrowing.", "A asked permission to borrow.")
        cfg = Config(fgd=FGDConfig(mode="on_demand"))
        s = session(base["text"], dict(base, episodes=[a, b]), config=cfg, local=local)
        s.initialize()
        self.assertEqual(parser.call_count, 0)
        self.assertEqual(s.graph.slots, {})
        self.assertFalse(s.ensure_fgd("N1")["cached"])
        step = s.trace.step
        self.assertTrue(s.ensure_fgd("N2")["cached"])
        self.assertEqual(parser.call_count, 1)
        increment = s.get_new_semantic_items(step)["slots"]
        self.assertEqual(len(increment), 1)
        self.assertEqual(increment[0]["value"], "A")
        self.assertNotIn("definition", increment[0])
        self.assertEqual(s.calls.usage["model_calls"], 1)

    def test_default_mock_has_no_claim_agnostic_invented_activity(self):
        s = run(room()["text"], transport=MockTransport(), actions=[("N0", "HasSubEvent")], output_dir=None)
        self.assertEqual(s.status, "completed")
        self.assertEqual(s.actions[0]["status"], "empty")
        self.assertEqual(s.graph.edges, {})

    def test_lazy_fgd_load_is_paid_only_once_and_can_be_disabled(self):
        parser = Mock(return_value=[])
        loader = Mock(return_value=(parser, Mock(), "local-fake"))
        local = LocalFGD(mode="pending", loader=loader)
        s = session(room()["text"], room(), config=Config(fgd=FGDConfig(mode="on_demand")), local=local)
        s.initialize()
        loader.assert_not_called()
        self.assertEqual(s.ensure_fgd("N0")["status"], "fgd_empty")
        self.assertEqual(s.ensure_fgd("N0")["status"], "fgd_empty")
        loader.assert_called_once()
        off = session(room()["text"], room(), config=Config(fgd=FGDConfig(mode="off")), local=local)
        off.initialize()
        self.assertEqual(off.ensure_fgd("N0")["status"], "fgd_disabled")
        parser.assert_called_once()

    def test_grounding_stage_is_registered_on_shared_transport(self):
        legacy = {"api": {"extra_body": {}}, "model": {"generation": "legacy"}, "llm_sampling": {}}
        with patch("cfqg.co_explore_v04.model.ProviderTransport") as wrapped:
            provider_transport(legacy, Config(model="selected", temperature=0.1), Mock())
        adapted = wrapped.call_args.args[0]
        self.assertEqual(adapted["model"]["grounding"], "selected")
        self.assertEqual(adapted["llm_sampling"]["grounding_temperature"], 0.1)
        self.assertNotIn("grounding", legacy["model"])

    def test_type_correct_but_semantically_bad_candidate_is_unreviewed(self):
        draft = node("A ground pigment with an unnamed artisan.")
        s = run(room()["text"], output_dir=None, transport=Scripted(room(), {"candidates": [draft]}),
                actions=[("N0", "HasSubEvent")])
        self.assertEqual(s.actions[0]["candidates"][0]["semantic_review"], "unchecked")
        self.assertEqual(s.status, "completed")
