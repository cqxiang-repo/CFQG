"""Offline regression checks for durable batch failure reporting and safe resume."""
import contextlib
import copy
import io
import os
from pathlib import Path
from unittest.mock import patch

from cfqg import cli
from cfqg.config import ConfigError
from cfqg.pipeline import run_claim
from cfqg.utils import read_json, write_json, write_jsonl


def check_batch_failures(case, root):
    for mode in ("after_response", "before_manifest", "secondary_report_failure", "batch_locked", "report_only", "partial", "interrupt"):
        with case.subTest(batch_failure=mode):
            work = case.work / ("fault_" + mode)
            work.mkdir()
            cfg = copy.deepcopy(case.cfg)
            for key in ("registry_path", "prompts_path", "assets_manifest_path"):
                cfg[key] = str(root / cfg[key])
            cfg["dataset"]["input_path"] = str(work / "input.jsonl")
            write_jsonl(work / "input.jsonl", [case.record, {**case.record, "claim_id":"SECOND"}])
            config_path = work / "config.json"
            write_json(config_path, {k:v for k,v in cfg.items() if not k.startswith("_")})
            batch_dir = work / "batch"
            args = ["--config",str(config_path),"--mock","--all","--output",str(batch_dir)]
            invocations = []
            def injected_run(record, config, directory, seed, mock, **kwargs):
                invocations.append(record["claim_id"])
                if mode == "before_manifest":
                    raise PermissionError(13, "synthetic manifest denial", str(directory / "run_manifest.json"))
                manifest = run_claim(record, config, directory, seed, mock, **kwargs)
                if mode == "partial" and len(invocations) == 1:
                    manifest.update(status="partial", technical_complete=False,
                                    decomposition_errors=[{"error":"Unanchored evoking span","node_id":"N2","call_id":"L00004"}])
                    write_json(directory / "run_manifest.json",manifest)
                    return manifest
                if mode == "interrupt":
                    raise KeyboardInterrupt
                if mode in ("after_response", "secondary_report_failure"):
                    raise PermissionError(13, "synthetic events denial", str(directory / "events.jsonl"))
                return manifest
            writes = 0
            def injected_write(path, value):
                nonlocal writes
                if Path(path).name == "batch_manifest.json":
                    writes += 1
                    if mode == "batch_locked" and writes > 2:
                        raise PermissionError(13, "synthetic batch denial", str(path))
                return write_json(path,value)
            reports = cli.write_batch_reports
            def injected_report(*args, **kwargs):
                if mode in ("secondary_report_failure", "report_only"):
                    raise ValueError("synthetic report failure")
                return reports(*args, **kwargs)
            out, err = io.StringIO(), io.StringIO()
            with patch.dict(os.environ,{"LOCALAPPDATA":str(work / "local")}), \
                 patch.object(cli,"run_claim",side_effect=injected_run), \
                 patch.object(cli,"write_json",side_effect=injected_write), \
                 patch.object(cli,"write_batch_reports",side_effect=injected_report), \
                 contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                result = cli.main(args)
            batch = read_json(batch_dir / "batch_manifest.json")
            if mode == "partial":
                case.assertEqual(result,1)
                case.assertEqual(batch["status"],"completed_with_errors")
                case.assertEqual(len(invocations),2)
                case.assertIn("Unanchored evoking span",out.getvalue())
                continue
            case.assertEqual(batch["status"],"interrupted" if mode != "batch_locked" else "running")
            # A locked original manifest remains at its last successful write;
            # the independent diagnostic report captures the interruption.
            case.assertEqual(len(invocations),1)
            case.assertEqual(result,130 if mode == "interrupt" else 2)
            if mode != "interrupt":
                diagnostics=list((work / "local/CFQG/diagnostics").glob("*.json"))
                case.assertTrue(diagnostics)
                case.assertTrue(all(read_json(f)["active_attempt"]["claim_id"] == case.record["claim_id"] for f in diagnostics))
                case.assertIn("[BATCH INTERRUPTED]",err.getvalue())
            if mode == "before_manifest":
                case.assertEqual(len(batch["entries"]),0)
                case.assertEqual(batch["unattempted_claim_count"],2)
                with patch.object(cli,"run_claim",side_effect=AssertionError("No duplicate request before offline recovery")), \
                     contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    case.assertEqual(cli.main(args+["--resume"]),2)
                continue
            if mode == "secondary_report_failure":
                case.assertEqual(batch["failure_history"][0]["exception_type"],"PermissionError")
                case.assertEqual(batch["failure_history"][1]["exception_type"],"ValueError")
                case.assertIn("synthetic events denial",err.getvalue())
            calls = {p:p.read_bytes() for p in batch_dir.glob("claims/001_*/attempt_001/calls/*.json")}
            case.assertTrue(calls)
            with patch.object(cli,"run_claim",wraps=run_claim) as resumed, \
                 contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                case.assertEqual(cli.main(args+["--resume"]),0)
            case.assertEqual(resumed.call_count,1)
            case.assertEqual(resumed.call_args.args[0]["claim_id"],"SECOND")
            case.assertTrue(all(p.read_bytes()==value for p,value in calls.items()))
            final=read_json(batch_dir / "batch_manifest.json")
            case.assertEqual(len(final["entries"]),2)
            case.assertEqual(final["status"],"completed")
    # The fallback diagnostic must redact secrets, even in a chained exception.
    batch={"entries":[]}
    work=case.work / "fault_redaction"
    with patch.dict(os.environ,{"LOCALAPPDATA":str(work)}), contextlib.redirect_stderr(io.StringIO()) as err:
        cli._record_batch_failure(batch,work,ValueError("unit-secret-only"),{"api_key":"unit-secret-only"})
    case.assertNotIn("unit-secret-only",err.getvalue())
    case.assertNotIn("unit-secret-only",Path(batch["last_failure_report"]).read_text(encoding="utf-8"))
