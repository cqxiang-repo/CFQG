"""Authoritative V2 acceptance journal: exact -> retrieval -> LLM -> commit."""
import json
from pathlib import Path

from adapters import digest, dumps, text_key
from embedding import VectorCache, similarities
from llm import RetryableError, ProviderContentRejected, InvalidModelResponse, atomic_json
from semantic_dedup import make_pair


def validate_equivalence(records, pairs):
    ids = [r.get("pair_id") for r in records]
    if any(not isinstance(i, str) for i in ids) or len(ids) != len(pairs) or set(ids) != {p["pair_id"] for p in pairs}:
        raise ValueError("Dedup pair IDs must match exactly, once each")
    for row in records:
        if set(row) != {"pair_id", "decision", "reason"} or row["decision"] not in ("DUPLICATE", "DISTINCT"):
            raise ValueError("Invalid dedup judgment")
        if not isinstance(row["reason"], str) or not row["reason"].strip():
            raise ValueError("Dedup reason must be nonempty")


def pair_batches(pairs, settings, batch_chars):
    batch, size = [], 2
    for pair in pairs:
        cost = len(dumps(pair)) + 1
        if cost > batch_chars:
            raise ValueError("A single dedup pair exceeds batch_chars; increase the explicit budget")
        if batch and (len(batch) >= settings["dedup_batch_size"] or size + cost > batch_chars):
            yield batch
            batch, size = [], 2
        batch.append(pair)
        size += cost
    if batch:
        yield batch


class AcceptanceState:
    def __init__(self, directory, dataset, units, config, client, encoder):
        self.directory, self.dataset, self.config, self.client = directory, dataset, config, client
        self.settings = config["semantic_dedup"]
        self.enabled = self.settings["enabled"]
        self.units = {u["source_unit_id"]: u for u in units}
        self.positions = {u["source_unit_id"]: i for i, u in enumerate(units)}
        self.signature = config["_run_signature"]
        self.processed, self.accepted, self.rejected = {}, [], []
        self.vectors = VectorCache(directory / "vectors", encoder) if self.enabled else None
        self.accepted_vectors = None
        self.prompt = (Path(__file__).parent / "prompts/semantic_equivalence.txt").read_text(encoding="utf-8")
        last = -1
        for path in sorted((directory / "dedup_events").glob("*.json")):
            event = json.loads(path.read_text(encoding="utf-8"))
            uid = event["source_unit_id"]
            if event.get("run_signature") != self.signature or uid not in self.positions or self.positions[uid] <= last:
                raise ValueError("Incompatible or unordered V2 acceptance journal")
            last = self.positions[uid]
            candidate = client.results["constructor"].get(uid)
            provider_skip = event["reason"] in {"PROVIDER_CONTENT_REJECTED", "INVALID_MODEL_RESPONSE"} and event["action"] == "reject" and uid in client.source_failures
            if (candidate is None and not provider_skip) or digest(dumps(candidate)) != event["constructor_sha256"]:
                raise ValueError("Committed Claim does not match the saved Constructor result")
            if event["action"] == "accept":
                audit = client.results["auditor"].get(uid)
                if not audit or audit["decision"] != "KEEP":
                    raise ValueError("Committed acceptance is missing its successful audit")
                if any(pid not in client.results["dedup"] or client.results["dedup"][pid]["decision"] != "DISTINCT"
                       for pid in event["compared_pair_ids"]):
                    raise ValueError("Committed acceptance is missing completed DISTINCT judgments")
            self._replay(event)

    def _replay(self, event):
        self.processed[event["source_unit_id"]] = event
        if event["action"] == "accept":
            self.accepted.append(event["record"])
        elif event["action"] == "reject":
            self.rejected.append(event)
        else:
            raise ValueError("Unknown acceptance journal action")

    def _commit(self, row, action, reason=None, match=None, pair_ids=()):
        uid = row["claim_id"]
        event = {"run_signature": self.signature, "source_unit_id": uid, "source_index": self.positions[uid],
            "constructor_sha256": digest(dumps(self.client.results["constructor"].get(uid))),
            "action": action, "reason": reason, "match": match, "compared_pair_ids": list(pair_ids),
            "record": {**row, "dedup": {"enabled": self.enabled, "run_signature": self.signature,
                "decision": action, "compared_pair_ids": list(pair_ids), "reason": reason, "match": match}}}
        atomic_json(self.directory / "dedup_events" / f"{self.positions[uid]:08d}.json", event)
        # Journal first, snapshot second: a crash between the two is replayable.
        self._replay(event)
        if self.accepted_vectors is not None and action == "accept" and self.enabled:
            self.accepted_vectors.append(self.vectors.vector(row["claim"]))
        self.snapshot()

    def snapshot(self):
        reserve = [uid for uid in self.units if uid not in self.processed
            and self.client.results["constructor"].get(uid, {}).get("eligible") is True
            and self.client.results["auditor"].get(uid, {}).get("decision") == "KEEP"]
        atomic_json(self.directory / "dedup_state.json", {"run_signature": self.signature,
            "semantic_dedup_enabled": self.enabled, "processed_ids": list(self.processed),
            "accepted_ids": [r["claim_id"] for r in self.accepted], "rejected_ids": [r["source_unit_id"] for r in self.rejected],
            "pending_reserve_ids": reserve, "completed_pair_ids": sorted(self.client.results["dedup"]),
            "embedding": self.vectors.encoder.metadata if self.enabled else None})
        decisions = []
        for path in sorted((self.directory / "dedup_pairs").glob("*.json")):
            pair = json.loads(path.read_text(encoding="utf-8"))
            result = self.client.results["dedup"].get(pair["pair_id"])
            if result:
                decisions.append({**pair, **result})
        from pipeline import write_jsonl
        write_jsonl(self.directory / "dedup_decisions.jsonl", decisions)

    def prime(self, rows):
        if not self.enabled:
            return
        seen = {text_key(r["claim"]) for r in self.accepted}
        texts = []
        for row in rows:
            key = text_key(row["claim"])
            if row["claim_id"] not in self.processed and key and key not in seen:
                seen.add(key)
                texts.append(row["claim"])
        self.vectors.ensure(texts)

    def _judge(self, pairs):
        missing = [p for p in pairs if p["pair_id"] not in self.client.results["dedup"]]
        self.client.cache_hits["dedup"] += len(pairs) - len(missing)
        if not missing:
            return
        for pair in missing:
            atomic_json(self.directory / "dedup_pairs" / (pair["pair_id"] + ".json"),
                        {**pair, "stage_contract": self.client.stage_contract("dedup")})
        try:
            self.client.generate("dedup", self.prompt, dumps(missing), lambda rows: validate_equivalence(rows, missing))
        except (RetryableError, ProviderContentRejected):
            if len(missing) == 1:
                raise
            middle = len(missing) // 2
            self._judge(missing[:middle])
            self._judge(missing[middle:])

    def process(self, row, rejection=None):
        uid = row["claim_id"]
        if uid in self.processed:
            return
        if self.processed and self.positions[uid] <= max(self.positions[x] for x in self.processed):
            raise ValueError("Sources must be consumed in deterministic order")
        if rejection:
            self._commit(row, "reject", rejection)
            return
        key = text_key(row["claim"])
        if not key:
            self._commit(row, "reject", "EMPTY_NORMALIZED_CLAIM")
            return
        for earlier in self.accepted:
            if key == text_key(earlier["claim"]) or row["source_group_id"] == earlier["source_group_id"]:
                self._commit(row, "reject", "DUPLICATE_CLAIM_OR_GROUP", {"claim_id": earlier["claim_id"]})
                return
        pair_ids = []
        if self.enabled:
            vector = self.vectors.vector(row["claim"])
            if self.accepted_vectors is None:
                self.vectors.ensure([r["claim"] for r in self.accepted])
                self.accepted_vectors = [self.vectors.vector(r["claim"]) for r in self.accepted]
            scores = similarities(self.accepted_vectors, vector)
            neighbors = {i for i, score in enumerate(scores) if score >= self.settings["threshold"]}
            fallback = self.settings["top_k_fallback"]
            neighbors.update(sorted(range(len(scores)), key=lambda i: (-scores[i], i))[:fallback])
            pairs = [make_pair(self.accepted[i], row, scores[i]) for i in sorted(neighbors)]
            for batch in pair_batches(pairs, self.settings, self.config["batch_chars"]):
                try:
                    self._judge(batch)
                except (ProviderContentRejected, InvalidModelResponse) as exc:
                    self.client.skip_source(uid, "dedup", exc)
                    self._commit(row, "reject", exc.reason, {"provider": exc.provider}, pair_ids)
                    return
                for pair in batch:
                    decision = self.client.results["dedup"][pair["pair_id"]]
                    pair_ids.append(pair["pair_id"])
                    if decision["decision"] == "DUPLICATE":
                        self._commit(row, "reject", "SEMANTIC_DUPLICATE",
                            {**pair, **decision, "claim_id": pair["id1"]}, pair_ids)
                        return
        self._commit(row, "accept", pair_ids=pair_ids)
