"""OpenAI-compatible streaming HTTP using only Python's standard library."""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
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


def parse_array(content):
    content = content.strip()
    if content.startswith("```") and content.endswith("```"):
        content = content.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    value = json.loads(content)
    if not isinstance(value, list) or not all(isinstance(x, dict) for x in value):
        raise ValueError("Response must be a JSON array of objects")
    return value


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
    def __init__(self, config, dataset_dir):
        self.config = config
        self.calls_dir = dataset_dir / "calls"
        self.calls_dir.mkdir(parents=True, exist_ok=True)
        self.key = os.environ.get(config["api_key_env"], "")
        if not self.key:
            raise FatalAPIError(f"Set environment variable {config['api_key_env']} before running")
        self.saved = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(self.calls_dir.glob("*.json"))]
        # A 'started' event is saved BEFORE network I/O, so interrupted attempts count too.
        self.request_count = len(self.saved)
        self.results = {"constructor": {}, "auditor": {}}
        for event in self.saved:
            if event.get("status") == "success":
                self.results[event["stage"]].update({r["id"]: r for r in event["records"]})

    def request(self, stage, system, user):
        if self.request_count >= self.config["max_requests_per_dataset"]:
            raise RequestLimitError("API request cap reached; increase max_requests_per_dataset to resume")
        cfg = self.config
        body = {"model": cfg["model"], "messages": [{"role": "system", "content": system},
                {"role": "user", "content": user}], "stream": True,
                "stream_options": {"include_usage": True}, "temperature": cfg["temperature"],
                "max_tokens": cfg["max_tokens"]}
        thinking = cfg[f"{stage}_thinking"]
        if thinking is not None:
            body["enable_thinking"] = thinking
        self.request_count += 1
        path = self.calls_dir / f"{self.request_count:07d}.json"
        event = {"stage": stage, "status": "started", "model": cfg["model"],
                 "utc": datetime.now(timezone.utc).isoformat(), "request_sha256": digest(dumps(body))}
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
        last = None
        for attempt in range(self.config["request_attempts"]):
            path, event = None, None
            try:
                content, path, event = self.request(stage, system, user)
                records = parse_array(content)
                validate(records)
                event.update(status="success", records=records)
                atomic_json(path, event)
                self.results[stage].update({r["id"]: r for r in records})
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
        for path in self.calls_dir.glob("*.json"):
            event = json.loads(path.read_text(encoding="utf-8"))
            usage = event.get("usage", {})
            unknown += int(not bool(usage))
            for key in totals:
                totals[key] += usage.get(key, 0) or 0
        return {"requests": self.request_count, "reported_tokens": totals, "requests_without_usage": unknown}
