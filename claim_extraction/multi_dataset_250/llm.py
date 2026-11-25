"""OpenAI-compatible streaming HTTP using only Python's standard library."""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
import hashlib
from datetime import datetime, timezone
from pathlib import Path

from adapters import digest, dumps


class FatalAPIError(RuntimeError):
    pass


class RequestLimitError(RuntimeError):
    pass


class RetryableError(RuntimeError):
    pass


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(temp, path)


ARRAY_RULE = "Return one JSON array of objects for this request, even for one input. For one input use [{...}], never a bare object. Do not add prose."


def parse_array(content, expected_count=None, normalizations=None):
    content = content.strip()
    if content.startswith("```") and content.endswith("```"):
        content = content.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    value = json.loads(content)
    if isinstance(value, dict) and expected_count == 1:
        value = [value]
        if normalizations is not None:
            normalizations.append({"type": "singleton_object_wrapped", "expected_count": 1})
    if not isinstance(value, list) or not all(isinstance(x, dict) for x in value):
        raise ValueError("Response must be a JSON array of objects")
    return value


def input_ids(stage, user):
    try:
        inputs = json.loads(user if stage == "dedup" else user.split("\n", 2)[2])
        key = "pair_id" if stage == "dedup" else "id"
        if not isinstance(inputs, list) or not inputs:
            return []
        ids = [r[key] for r in inputs if isinstance(r, dict) and isinstance(r.get(key), str)]
        return ids if len(ids) == len(inputs) and len(set(ids)) == len(ids) else []
    except (ValueError, IndexError, TypeError):
        return []


def stream_response(response):
    pieces, usage, finished, done = [], {}, None, False
    for raw in response:
        line = raw.decode("utf-8").strip()
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            done = True
            break
        chunk = json.loads(data)
        if chunk.get("error"):
            raise RetryableError("Server reported an error in the event stream")
        if chunk.get("usage"):
            usage = chunk["usage"]
        for choice in chunk.get("choices") or []:
            if choice.get("index", 0) != 0:
                continue
            text = choice.get("delta", {}).get("content")
            if isinstance(text, str):
                pieces.append(text)
            if choice.get("finish_reason"):
                finished = choice["finish_reason"]
    if finished != "stop":
        raise RetryableError(f"Incomplete/refused model response (finish_reason={finished}, done={done})")
    return "".join(pieces), usage


class Client:
    def __init__(self, config, dataset_dir, require_key=True):
        self.config = config
        self.calls_dir = dataset_dir / "calls"
        self.calls_dir.mkdir(parents=True, exist_ok=True)
        self.key = os.environ.get(config["api_key_env"], "")
        if require_key and not self.key:
            raise FatalAPIError(f"Set environment variable {config['api_key_env']} before running")
        self.saved = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(self.calls_dir.glob("*.json"))]
        self.saved_files = list(sorted(self.calls_dir.glob("*.json")))
        self.recovery_dir = dataset_dir / "response_recovery"
        self.response_recoveries = 0
        # A 'started' event is saved BEFORE network I/O, so interrupted attempts count too.
        self.request_count = len(self.saved)
        self.results = {"constructor": {}, "auditor": {}, "dedup": {}}
        self.cache_hits = {"constructor": 0, "auditor": 0, "dedup": 0}
        for event in self.saved:
            if event.get("status") == "success" and event.get("stage") in self.results:
                stage = event["stage"]
                if stage == "dedup" and event.get("stage_contract") != self.stage_contract(stage):
                    raise ValueError("Incompatible dedup judgment cache")
                key = "pair_id" if stage == "dedup" else "id"
                self.results[stage].update({r[key]: r for r in event["records"]})
        for path in sorted(self.recovery_dir.glob("call_*.json")):
            recovery = json.loads(path.read_text(encoding="utf-8"))
            stage = recovery["stage"]
            source = self.calls_dir / recovery["original_call_file"]
            if recovery["stage_contract"] != self.stage_contract(stage) or hashlib.sha256(source.read_bytes()).hexdigest() != recovery["original_call_sha256"]:
                raise ValueError("Incompatible or modified response recovery cache")
            key = "pair_id" if stage == "dedup" else "id"
            for row in recovery["records"]:
                self.results[stage].setdefault(row[key], row)
            self.response_recoveries += 1

    def stage_contract(self, stage):
        if stage != "dedup":
            return self.config.get("_run_signature")
        settings = self.config["semantic_dedup"]
        prompt = (Path(__file__).parent / "prompts/semantic_equivalence.txt").read_text(encoding="utf-8")
        return digest(dumps({"settings": settings, "prompt": prompt,
            "model": settings.get("dedup_model") or self.config["model"],
            "run_contract": self.config.get("_run_signature")}))

    def request_body(self, stage, system, user, enforce_array=True):
        cfg = self.config
        settings = cfg.get("semantic_dedup", {})
        model = (settings.get("dedup_model") or cfg["model"]) if stage == "dedup" else cfg["model"]
        body = {"model": model, "messages": [{"role": "system", "content": system + ("\n\n" + ARRAY_RULE if enforce_array else "")},
                {"role": "user", "content": user}], "stream": True,
                "stream_options": {"include_usage": True}, "temperature": cfg["temperature"],
                "max_tokens": cfg["max_tokens"]}
        thinking = settings["dedup_thinking"] if stage == "dedup" else cfg[f"{stage}_thinking"]
        if thinking is not None:
            body["enable_thinking"] = thinking
        return body

    def recover_saved_response(self, stage, system, user, validate, persist=True):
        ids = input_ids(stage, user)
        if len(ids) != 1:
            return None
        valid_digests = {digest(dumps(self.request_body(stage, system, user, enforce_array=value))) for value in (False, True)}
        for path, event in reversed(list(zip(self.saved_files, self.saved))):
            if (event.get("stage") != stage or event.get("status") != "validation_error"
                or event.get("error") != "Response must be a JSON array of objects"
                or event.get("input_ids") != ids or event.get("request_sha256") not in valid_digests):
                continue
            normalizations = []
            try:
                records = parse_array(event["content"], expected_count=1, normalizations=normalizations)
                if not normalizations:
                    continue
                validate(records)
            except (ValueError, KeyError, TypeError):
                continue
            recovery = {"stage": stage, "stage_contract": self.stage_contract(stage), "records": records,
                "normalizations": normalizations, "original_call_file": path.name,
                "original_call_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "original_request_sha256": event["request_sha256"], "paid_requests_added": 0,
                "note": "Mechanical singleton wrapping only; full caller schema/ID validation passed. Original call unchanged."}
            if persist:
                atomic_json(self.recovery_dir / ("call_" + path.stem + ".json"), recovery)
                key = "pair_id" if stage == "dedup" else "id"
                self.results[stage].update({r[key]: r for r in records})
                self.response_recoveries += 1
            return recovery
        return None

    def request(self, stage, system, user):
        if not self.key:
            raise FatalAPIError(f"Set environment variable {self.config['api_key_env']} before making API requests")
        if self.request_count >= self.config["max_requests_per_dataset"]:
            raise RequestLimitError("API request cap reached; increase max_requests_per_dataset to resume")
        cfg = self.config
        body = self.request_body(stage, system, user)
        model = body["model"]
        self.request_count += 1
        path = self.calls_dir / f"{self.request_count:07d}.json"
        event = {"stage": stage, "status": "started", "model": model, "stage_contract": self.stage_contract(stage),
                 "utc": datetime.now(timezone.utc).isoformat(), "request_sha256": digest(dumps(body))}
        event["input_ids"] = input_ids(stage, user)
        atomic_json(path, event)
        try:
            request = urllib.request.Request(cfg["base_url"].rstrip("/") + "/chat/completions",
                data=dumps(body).encode("utf-8"), headers={"Authorization": "Bearer " + self.key,
                "Content-Type": "application/json", "Accept": "text/event-stream"}, method="POST")
            with urllib.request.urlopen(request, timeout=cfg["timeout_seconds"]) as response:
                content, usage = stream_response(response)
            event.update(content=content, usage=usage)
            return content, path, event
        except urllib.error.HTTPError as exc:
            code = exc.code
            exc.close()
            event.update(status="http_error", http_status=code)
            atomic_json(path, event)
            # Authentication, endpoint and parameter errors should fail immediately.
            if code not in (408, 409, 429) and code < 500:
                raise FatalAPIError(f"HTTP {code}: check model, endpoint, API key and thinking configuration") from None
            raise RetryableError(f"HTTP {code}") from None
        except Exception as exc:
            event.update(status="transport_error", error_type=type(exc).__name__)
            atomic_json(path, event)
            raise RetryableError(type(exc).__name__) from None

    def generate(self, stage, system, user, validate):
        recovered = self.recover_saved_response(stage, system, user, validate)
        if recovered is not None:
            return recovered["records"]
        ids = input_ids(stage, user)
        last = None
        for attempt in range(self.config["request_attempts"]):
            path, event = None, None
            try:
                content, path, event = self.request(stage, system, user)
                normalizations = []
                records = parse_array(content, expected_count=len(ids) if ids else None, normalizations=normalizations)
                if normalizations:
                    event["normalizations"] = normalizations
                validate(records)
                event.update(status="success", records=records)
                event["stage_contract"] = self.stage_contract(stage)
                atomic_json(path, event)
                key = "pair_id" if stage == "dedup" else "id"
                self.results[stage].update({r[key]: r for r in records})
                return records
            except (RetryableError, ValueError) as exc:
                last = exc
                if event is not None:
                    event.update(status="validation_error", error=str(exc))
                    atomic_json(path, event)
                if attempt + 1 < self.config["request_attempts"]:
                    time.sleep(min(2 ** attempt, 8))
        raise RetryableError(f"{stage} failed after retries: {last}")

    def usage(self):
        totals = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
        unknown = 0
        stages = {}
        inputs_by_stage = {}
        for path in self.calls_dir.glob("*.json"):
            event = json.loads(path.read_text(encoding="utf-8"))
            usage = event.get("usage", {})
            stage = stages.setdefault(event["stage"], {"requests": 0, "failed_or_unfinished": 0,
                "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0})
            stage["requests"] += 1
            inputs_by_stage.setdefault(event["stage"], set()).update(event.get("input_ids", []))
            stage["failed_or_unfinished"] += int(event.get("status") != "success")
            unknown += int(not bool(usage))
            for key in totals:
                totals[key] += usage.get(key, 0) or 0
                stage[key] += usage.get(key, 0) or 0
        for name in stages:
            stages[name]["unique_inputs"] = len(inputs_by_stage[name])
        return {"requests": self.request_count, "reported_tokens": totals, "requests_without_usage": unknown,
                "stages": stages, "cache_hits_this_process": self.cache_hits, "response_recoveries": self.response_recoveries}
