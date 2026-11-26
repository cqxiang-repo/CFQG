"""Focused subchecks called by the existing bounded revision suite."""
import contextlib
import copy
import csv
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from unittest.mock import patch

from cfqg.action_outcomes import export_action_outcomes, read_jsonl
from cfqg.analysis_compatibility import BASELINE_CORE, compatible_core
from cfqg.analyze_search import analyze_search
from cfqg.cli import main as cli
from cfqg.metrics import local_observation_stats, retryable_claim, technical_integrity
from cfqg.mock import mock_response
from cfqg.registry import Registry
from cfqg.shared_initial import prepare_initial_states
from cfqg.utils import read_json, write_json, write_jsonl


class StatusLocalChecks:
    @staticmethod
    def limited_pool(registry, graph, counts, depth, attempts=1):
        root = graph.initial_roots[0]
        return [(root, relation) for relation in ("Causes", "HasSubEvent", "HinderedBy", "isAfter", "isBefore")
                if not counts.get((root, relation))]

    def focused_config(self):
        cfg = copy.deepcopy(self.cfg)
        cfg["search"].update(max_expansion_calls=5, checkpoints=[0, 1, 2, 3, 4, 5])
        cfg["decomposition"]["max_calls_per_claim"] = 6
        cfg["generation"]["enabled"] = False
        return cfg

    def fixture(self, modes, root_empty=False, child_failure=False, feasible=True, family_failure=False):
        counter = 0
        def response(stage, user, cid):
            nonlocal counter
            if stage == "expansion":
                mode = modes[min(counter, len(modes) - 1)]
                counter += 1
                if mode == "api":
                    raise OSError("synthetic Expansion transport failure")
                if mode == "parse":
                    return "invalid Expansion response"
                if mode == "none":
                    return "[NO_EXPANSION]\nreason: normal no tail\n[/NO_EXPANSION]"
                text = "A helped B revise B's paper." if mode == "rejected" else "A gave B feedback."
                return "[EXPANSION]\ntext: {}\nkind: situation\nx: A\no: B\nparticipant_roles: A=provider; B=recipient\n[/EXPANSION]".format(text)
            if stage == "decomposition":
                if root_empty:
                    return "\n".join("[{}]\nNONE\n[/{}]".format(tag, tag) for tag in ("FRAMES", "FRAME_ELEMENTS", "OPEN_SLOTS", "ENTITIES"))
                if child_failure and "Target node: A gave B feedback." in user:
                    return "invalid child decomposition"
            if stage == "feasibility":
                if feasible == "failed" or (feasible == "partial" and re.findall(r"^\[(C[0-9]+)\]",user,re.M) != ["C1"]):
                    return "invalid Feasibility response"
                text = mock_response(stage, user, cid)
                return text if feasible else text.replace("relevant: yes", "relevant: no")
            if stage == "family":
                if family_failure:
                    return "invalid Family response"
                ids = re.findall(r"^\[(C[0-9]+)\]", user, re.M)
                return ("[ASSIGNMENTS]\n" + "\n".join(candidate + " | N%d" % (i + 1) for i, candidate in enumerate(ids))
                        + "\n[/ASSIGNMENTS]\n[NEW_FAMILIES]\n"
                        + "\n".join("N%d | Synthetic distinct verification target %s" % (i + 1, candidate) for i, candidate in enumerate(ids))
                        + "\n[/NEW_FAMILIES]")
            return mock_response(stage, user, cid)
        return response

    def focused_run(self, name, modes, **options):
        cfg = self.focused_config()
        if options.get("feasible") == "partial":cfg["feasibility"]["batch_size"] = 1
        with patch.object(Registry, "legal_actions", self.limited_pool), patch("cfqg.mock.mock_response", side_effect=self.fixture(modes, **options)):
            result = self.run_mock(name, cfg)
        return result, read_jsonl(self.work / name / "action_outcomes.jsonl")

    def check_status_and_local_matrix(self):
        for label, modes, options, expected in (
            ("accepted", ["accepted"], {}, "search_complete"),
            ("normal_none", ["none"], {}, "search_complete"),
            ("normal_rejected", ["rejected"], {}, "search_complete"),
            ("normal_invalid", ["none"], {"feasible": False}, "no_feasible_family"),
            ("normal_empty", ["none"], {"root_empty": True}, "no_candidate_slots"),
            ("api_partial", ["accepted", "rejected", "none", "api", "accepted"], {}, "partial"),
            ("parse_partial", ["accepted", "rejected", "none", "parse", "accepted"], {}, "partial"),
            ("api_no_usable", ["api"], {"root_empty": True}, "failed"),
            ("child_failure", ["accepted"], {"child_failure": True}, "partial"),
            ("feasibility_failure", ["accepted"], {"feasible": "failed"}, "failed"),
            ("feasibility_partial", ["accepted"], {"feasible": "partial"}, "partial"),
            ("family_failure", ["accepted"], {"family_failure": True}, "partial"),
        ):
            with self.subTest(status_case=label):
                result, rows = self.focused_run(label, modes, **options)
                self.assertEqual(result["status"], expected)
                self.assertEqual(result["atomic_attempts"], 5)
                self.assertEqual(result["totals"]["calls_by_stage"]["expansion"], 5)
                complete = expected in {"search_complete", "no_feasible_family", "no_candidate_slots"}
                self.assertEqual(result["technical_complete"], complete)
                self.assertEqual(retryable_claim(result), not complete)
                terminal = [event for event in read_jsonl(self.work / label / "events.jsonl") if event["event_type"] == "run_finished"][-1]
                self.assertEqual(terminal["status"], expected)
                if label in {"api_partial", "parse_partial"}:
                    self.assertTrue(all(row["marginal_family_gain"] is None for row in rows))
                    self.assertEqual([row["local_observed_gain"] for row in rows[1:]], [1, 0, 0, None, 1])
                if label in {"child_failure","feasibility_failure","feasibility_partial","family_failure"}:
                    self.assertTrue(all(row["local_observed_gain"] is None for row in rows[1:]))
                if label in {"normal_none", "normal_rejected"}:
                    self.assertTrue(all(row["local_output_complete"] and row["local_observed_gain"] == 0 for row in rows[1:]))
                if label == "api_no_usable":
                    stats = local_observation_stats(rows)
                    self.assertIsNone(stats["mean_local_observed_gain"])
                    self.assertIsNone(stats["local_zero_gain_rate"])
                    self.assertEqual(stats["technical_failure_rate"], 1)
        evidence = {"status":"search_complete", "generation_enabled":False,"atomic_failed":0,
            "decomposition_failed_count":0,"decomposition_skipped_budget_count":1,
            "candidate_count":1,"feasibility_evaluated":1,"feasibility_complete":True,
            "family_complete":True,"action_outcomes_complete":False,"family_count":1}
        self.assertTrue(retryable_claim(evidence))
        self.assertIn("decomposition_incomplete", technical_integrity(evidence)["technical_failure_reasons"])

    def check_export_failure_and_local_data_integrity(self):
        with patch("cfqg.pipeline.export_action_outcomes", side_effect=RuntimeError("synthetic output export failure")):
            result, _ = self.focused_run_without_rows("export_failure", ["none"])
        self.assertEqual(result["status"], "partial")
        self.assertTrue(retryable_claim(result))
        self.assertIn("action_outcomes_incomplete", result["technical_failure_reasons"])
        for filename in ("graph_final.json", "candidates.jsonl", "candidates_raw.jsonl", "feasibility.jsonl", "families.json", "events.jsonl"):
            self.assertTrue((self.work / "export_failure" / filename).exists())
        self.assertEqual(read_json(self.work / "export_failure/metrics.json")["status"], "partial")
        result, rows = self.focused_run("local_corruption_source", ["accepted"])
        copy = self.work / "local_corruption"
        shutil.copytree(self.work / "local_corruption_source", copy)
        call_id = rows[1]["expansion_call_id"]
        (copy / "calls" / (call_id + ".json")).unlink()
        summary = export_action_outcomes(copy, output=self.work / "corruption_derived")
        derived = read_jsonl(self.work / "corruption_derived/action_outcomes.jsonl")
        self.assertFalse(summary["reward_complete"])
        self.assertFalse(derived[1]["local_output_complete"])
        self.assertIsNone(derived[1]["local_observed_gain"])
        self.assertTrue(derived[2]["local_output_complete"])
        self.assertEqual(derived[2]["local_observed_gain"], 1)
        self.assertTrue(all(row["marginal_family_gain"] is None for row in derived))

    def focused_run_without_rows(self, name, modes):
        with patch.object(Registry, "legal_actions", self.limited_pool), patch("cfqg.mock.mock_response", side_effect=self.fixture(modes)):
            return self.run_mock(name, self.focused_config()), None

    def check_local_csv_and_empty_samples(self):
        result, rows = self.focused_run("local_csv", ["accepted", "rejected", "none", "api", "accepted"])
        summary = analyze_search([self.work / "local_csv"], self.work / "local_csv_analysis")
        self.assertEqual(summary["paired_claim_count"], 0)
        self.assertEqual(summary["statuses"]["partial"], 1)
        metrics = read_json(self.work / "local_csv/action_outcomes_summary.json")
        self.assertEqual(metrics["initial_local_observed_gain"], 2)
        self.assertEqual(metrics["local_complete_steps"], 4)
        self.assertEqual(metrics["local_complete_rate"], 0.8)
        self.assertEqual(metrics["mean_local_observed_gain"], 0.5)
        self.assertEqual(metrics["local_zero_gain_rate"], 0.5)
        self.assertEqual(metrics["technical_failure_count"], 1)
        columns = {"local_complete_steps", "local_complete_rate", "mean_local_observed_gain",
                   "local_zero_gain_rate", "technical_failure_count", "technical_failure_rate"}
        for filename in ("claim_summary.csv", "relation_stats.csv", "depth_stats.csv"):
            with (self.work / "local_csv_analysis" / filename).open(encoding="utf-8-sig", newline="") as stream:
                reader = csv.DictReader(stream)
                self.assertTrue(columns <= set(reader.fieldnames))
                data = list(reader)
                self.assertTrue(data)
                if filename == "claim_summary.csv":
                    self.assertEqual(float(data[0]["mean_local_observed_gain"]), 0.5)
        exported = read_jsonl(self.work / "local_csv_analysis/all_action_outcomes.jsonl")
        self.assertEqual([row["local_observed_gain"] for row in exported], [row["local_observed_gain"] for row in rows])
        empty = local_observation_stats([rows[0]])
        self.assertEqual(empty["executed_action_count"], 0)
        for key in ("local_complete_rate", "mean_local_observed_gain", "local_zero_gain_rate", "technical_failure_rate"):
            self.assertIsNone(empty[key])

    def check_shared_retry_and_normal_skip(self):
        cfg = self.focused_config()
        root = Path(__file__).resolve().parents[1]
        for key in ("registry_path", "prompts_path", "assets_manifest_path"):
            cfg[key] = str(root / cfg[key])
        source = self.work / "retry_input.jsonl"
        write_jsonl(source, [self.record])
        cfg["dataset"]["input_path"] = str(source)
        config = self.work / "retry_config.json"
        write_json(config, {k:v for k,v in cfg.items() if not k.startswith('_')})
        prepare_initial_states(cfg, source, self.work / "retry_shared", True)
        args = ["--config", str(config), "--input", str(source), "--all", "--shared-init-dir", str(self.work / "retry_shared"),
                "--output", str(self.work / "retry_batch"), "--mock"]
        with contextlib.redirect_stdout(io.StringIO()), patch.object(Registry,"legal_actions", self.limited_pool), patch("cfqg.mock.mock_response",side_effect=self.fixture(["none","api","none","none","none"])):
            self.assertEqual(cli(args), 1)
        batch = read_json(self.work / "retry_batch/batch_manifest.json")
        old = batch["entries"][0]
        old_path = self.work / "retry_batch" / old["attempt_path"]
        original = {path:path.read_bytes() for path in old_path.rglob('*') if path.is_file()}
        shared = {path:path.read_bytes() for path in (self.work/"retry_shared").rglob('*') if path.is_file()}
        with contextlib.redirect_stdout(io.StringIO()), patch.object(Registry,"legal_actions", self.limited_pool), patch("cfqg.mock.mock_response",side_effect=self.fixture(["none"])):
            self.assertEqual(cli(args+["--resume","--retry-failed"]), 0)
            self.assertEqual(cli(args+["--resume","--retry-failed"]), 0)
        current = read_json(self.work / "retry_batch/batch_manifest.json")
        self.assertEqual(len(current["history"]),1)
        self.assertEqual(current["entries"][0]["manifest"]["status"],"search_complete")
        new = current["entries"][0]["manifest"]
        for key in ("seed","config_hash","shared_initial_hash","predicted_objective","budget"):
            self.assertEqual(new[key],old["manifest"][key])
        self.assertNotIn("initialization",new["totals"]["calls_by_stage"])
        self.assertTrue(all(path.read_bytes()==raw for path,raw in original.items()))
        self.assertTrue(all(path.read_bytes()==raw for path,raw in shared.items()))
        report = read_json(self.work/"retry_batch/summary.json")
        self.assertEqual(report["historical_attempt_statuses"],{"partial":1})
        self.assertEqual(report["first_attempt_statuses"],{"partial":1})
        self.assertEqual(report["all_attempts_totals"]["calls"],old["manifest"]["totals"]["calls"]+new["totals"]["calls"])
        no_family_args = [str(self.work/"normal_batch") if item==str(self.work/"retry_batch") else item for item in args]
        with contextlib.redirect_stdout(io.StringIO()), patch.object(Registry,"legal_actions",self.limited_pool), patch("cfqg.mock.mock_response",side_effect=self.fixture(["none"],feasible=False)):
            self.assertEqual(cli(no_family_args),0)
            first = read_json(self.work/"normal_batch/batch_manifest.json")
            self.assertEqual(first["entries"][0]["manifest"]["status"],"no_feasible_family")
            self.assertEqual(cli(no_family_args+["--resume","--retry-failed"]),0)
        self.assertFalse(read_json(self.work/"normal_batch/batch_manifest.json")["history"])

    def check_baseline_analysis_upgrade(self):
        self.assertTrue(compatible_core(BASELINE_CORE))
        self.assertFalse(compatible_core("unapproved-source"))
        # Use a pristine 6406ef6 runtime, not a fabricated old status, when available.
        baseline = Path(r"C:\Users\chen\Documents\ChatGPT\CounterFactual Question Generation\search_revision_20261125\github_release\source\CFQG_FUNDAMENTAL_ALGORITHM\BFS")
        if not baseline.exists():
            # Portable export: the explicit baseline guard and old-status retry rule remain covered.
            evidence={"status":"search_complete","generation_enabled":False,"atomic_failed":1,
                      "slots_unique":1,"feasibility_evaluated":1,"family_complete":True,"action_outcomes_complete":False}
            self.assertTrue(retryable_claim(evidence))
            return
        root=Path(__file__).resolve().parents[1]
        cfg=self.focused_config()
        for key in ("registry_path","prompts_path","assets_manifest_path"):
            cfg[key]=str(root/cfg[key])
        source=self.work/"baseline_claim.jsonl"
        write_jsonl(source,[self.record])
        cfg["dataset"]["input_path"]=str(source)
        config=self.work/"baseline_config.json"
        write_json(config,{k:v for k,v in cfg.items() if not k.startswith('_')})
        shared=self.work/"baseline_shared"
        batch_dir=self.work/"baseline_batch"
        prepare=subprocess.run([sys.executable,str(baseline/"scripts/prepare_initial_states.py"),"--config",str(config),"--input",str(source),"--output",str(shared),"--mock"],capture_output=True)
        self.assertEqual(prepare.returncode,0,prepare.stderr.decode(errors='replace'))
        args=["--config",str(config),"--input",str(source),"--all","--shared-init-dir",str(shared),"--output",str(batch_dir),"--mock"]
        program="""import sys,json
from unittest.mock import patch
sys.path.insert(0,sys.argv[1])
from cfqg.cli import main
from cfqg.mock import mock_response
counter=0
def fixture(stage,user,cid):
    global counter
    if stage=='expansion':
        counter+=1
        if counter==2:return 'bad expansion format'
    return mock_response(stage,user,cid)
with patch('cfqg.mock.mock_response',side_effect=fixture):
    raise SystemExit(main(json.loads(sys.argv[2])))
"""
        first=subprocess.run([sys.executable,"-c",program,str(baseline/"src"),json.dumps(args)],capture_output=True)
        self.assertEqual(first.returncode,0,first.stderr.decode(errors='replace'))
        old_batch=read_json(batch_dir/"batch_manifest.json")
        old=old_batch["entries"][0]
        self.assertEqual(old["manifest"]["status"],"search_complete")
        self.assertEqual(old["manifest"]["atomic_failed"],1)
        preserved={path:path.read_bytes() for path in (batch_dir/old["attempt_path"]).rglob('*') if path.is_file()}
        preserved.update({path:path.read_bytes() for path in shared.rglob('*') if path.is_file()})
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli(args+["--resume","--retry-failed"]),0)
        upgraded=read_json(batch_dir/"batch_manifest.json")
        self.assertEqual(len(upgraded["history"]),1)
        self.assertEqual(upgraded["analysis_compatibility_history"][0]["from_core"],BASELINE_CORE)
        self.assertEqual(upgraded["entries"][0]["manifest"]["shared_initial_hash"],old["manifest"]["shared_initial_hash"])
        self.assertTrue(all(path.read_bytes()==raw for path,raw in preserved.items()))
