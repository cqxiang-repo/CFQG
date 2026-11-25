"""Local, deterministic source adapters. No model calls or label-derived evidence."""
from __future__ import annotations

import ast
import hashlib
import json
import unicodedata
from pathlib import Path

NAMES = {"rocstories": "ROCStories", "share": "SHARE", "msc": "MSC",
         "teleantifraud": "TeleAntiFraud-28k", "dialfact": "DialFact-Personal"}
DEFAULT_DATASETS = ("rocstories", "share", "msc", "teleantifraud")
POLICIES = {
    "dialfact": "DialFact-Personal: use only Personal responses and their ordered dialogue context as scenario material. Prefer a response already expressing a concrete interpersonal commitment with a viable verifier; make it self-contained if needed (construction_mode=direct). Local adaptation is allowed only when context supplies an interpersonal scenario (construction_mode=adapted). Reject generic opinions, public facts, private experiences with no verifier-linked basis. Never mechanically change 'I traveled' into 'We traveled'. Alternative responses are separate choices, NOT consecutive turns. Original type/NEI labels are not truth labels; Wikipedia evidence is excluded. Include construction_mode as required by the dataset schema.",
    "rocstories": "Source-inspired construction. Select one concrete interpersonal claim from a story. Relations (including family, school and work), events/actions, established agreements and grounded states are all allowed. Either participant may be A. Local coherent adaptations, including perspective and action direction, are allowed. Do not manufacture a new relationship unrelated to the source, enumerate kinship variants or default to shared episodes. A bare family title is acceptable only when it implies a meaningful verifier-linked knowledge basis.",
    "share": "Source-inspired construction, one claim per movie/character-pair trajectory. Use character relations, cooperation, concrete actions, dialogue history, roles, established agreements and grounded states without a fixed priority for shared memory. Select a local coherent scenario; perspective changes and reasonable adaptations are allowed. Keep necessary context, omit distracting plot chains or names. Fictional human characters are allowed; do not use nonviable verifiers or treat scripts as verified memory.",
    "msc": "Source-inspired construction, one claim per initial_data_id across sessions. Use concrete prior interactions, advice, assistance, promises or exchanged records. Other forms are welcome when supported by the scenario. A claim about prior communication must explicitly assert that it happened. A present request, invitation, preference or future intention alone is not eligible. Discussing a trip is not joint travel. Respect the inferred alternating speaker convention and do not treat inferred identities or adapted scenarios as verified memories.",
    "teleantifraud": "One claim per call episode. Prefer an actually uttered, trust-relevant assertion by the participant seeking to establish credibility, especially a concrete identity/relationship, user-linked professional role, case responsibility, prior operation, business state or established authorization. Choose the other participant only if their assertion independently has meaningful verification value. Do not default to an order, appointment, request, agreement to click or generic service promise. Preserve the actual assertion, speaker direction, modality and core meaning. Minimal self-contained reformulation is allowed; do not turn generic institutional identity into a fabricated personal case history. Generic affiliation without independent verifier grounding is insufficient. Do not use fraud labels, classifier answers, payment instructions or links. Attested assertions are not verified truths. Reject if no eligible assertion exists, even when the coverage preference favors a form."
}


def dumps(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def text_key(text):
    """Exact surface dedup after Unicode/case/punctuation normalization; not semantic dedup."""
    text = unicodedata.normalize("NFKC", text).casefold()
    return "".join(c for c in text if c.isalnum())


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def read_lines(path):
    with path.open(encoding="utf-8-sig") as handle:
        for line_number, line in enumerate(handle, 1):
            if line.strip():
                try:
                    yield line_number, json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"Invalid JSON: {path}:{line_number}") from exc


def unique(items):
    seen = set()
    out = []
    for item in items:
        key = dumps(item)
        if key not in seen:
            seen.add(key)
            out.append(item)
    return out


def turns(rows, alternating=False):
    out = []
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError("Dialogue turns must be objects")
        text = row.get("text", row.get("content"))
        speaker = row.get("speaker", row.get("role", row.get("id")))
        if not speaker and alternating:
            speaker = f"Speaker {i % 2 + 1}"
        if isinstance(text, str) and text.strip():
            if not isinstance(speaker, str) or not speaker:
                raise ValueError("Nonempty dialogue turn has no speaker")
            out.append({"speaker": speaker, "text": text.strip()})
    return out


def make_unit(dataset, key, evidence, source_files, **metadata):
    return {"source_dataset": NAMES[dataset], "source_unit_id": f"{NAMES[dataset]}-{digest(key)[:20]}",
            "source_group_id": f"{NAMES[dataset]}-{digest(key)[:20]}",
            "source_key": key, "evidence": evidence,
            "source_files": sorted(set(map(str, source_files))), "metadata": metadata}


def rocstories(path, options):
    split = options.get("split", "train")
    with path.open(encoding="utf-8-sig") as handle:
        for i, line in enumerate(handle, 1):
            if line.strip():
                yield make_unit("rocstories", f"{split}:line:{i}",
                                [{"kind": "story", "text": line.strip()}], [path], split=split, line=i)


def share(path, options):
    data = read_json(path)
    if not isinstance(data, dict):
        raise ValueError("SHARE input must be a character-pair keyed JSON object")
    for pair, record in data.items():
        try:
            characters = ast.literal_eval(pair)
        except (SyntaxError, ValueError):
            # The public dump has a few unescaped apostrophes in names.
            parts = pair[2:-2].split("', '") if pair.startswith("('") and pair.endswith("')") else []
            characters = tuple(parts)
        if not isinstance(characters, tuple) or len(characters) != 2 or not all(isinstance(x, str) for x in characters):
            raise ValueError(f"Invalid SHARE pair: {pair}")
        memories, events, dialogues = [], [], []
        for session in record["dialogue"]:
            for field, bucket in [("Shared memory", memories), ("Mutual event", events)]:
                for text in session.get(field, []):
                    if isinstance(text, str) and text.strip():
                        bucket.append({"kind": field, "session": session["session"], "text": text.strip()})
            for turn in turns(session.get("dialogues", [])):
                dialogues.append({"kind": "dialogue", "session": session["session"], **turn})
        def unique_text(items):
            seen = set()
            result = []
            for item in items:
                if item["text"] not in seen:
                    seen.add(item["text"])
                    result.append(item)
            return result
        evidence = unique_text(memories) + unique_text(events) + unique(dialogues)
        yield make_unit("share", dumps([record.get("movie"), sorted(characters)]), evidence, [path],
                        movie=record.get("movie"), characters=list(characters))


def msc(path, options):
    split = options.get("split", "train")
    files = sorted(path.glob(f"session_*/{split}.txt"))
    if not files:
        raise ValueError(f"No MSC session_*/{split}.txt under {path}")
    groups = {}
    for file in files:
        for line, record in read_lines(file):
            key = record["metadata"]["initial_data_id"]
            group = groups.setdefault(key, {"previous": [], "current": [], "files": [], "locations": []})
            group["files"].append(file)
            group["locations"].append(f"{file.parent.name}:{line}")
            for previous in record.get("previous_dialogs", []):
                dialogue = turns(previous["dialog"], alternating=True)
                # Time-back varies with current session; identity is dialogue content only.
                group["previous"].append({"kind": "previous_dialogue", "turns": dialogue})
            group["current"].append({"kind": "current_dialogue", "turns": turns(record["dialog"], alternating=True)})
    for key, group in groups.items():
        previous = unique(group["previous"])
        previous_keys = {dumps(x["turns"]) for x in previous}
        current = [x for x in unique(group["current"]) if dumps(x["turns"]) not in previous_keys]
        evidence = []
        # Split only on complete turns, preserving dialogue identity and previous/current status.
        for dialogue in previous + current:
            did = digest(dumps(dialogue["turns"]))[:16]
            for turn in dialogue["turns"]:
                evidence.append({"kind": dialogue["kind"], "dialogue_id": did, **turn})
        yield make_unit("msc", key, evidence, group["files"], split=split,
                        initial_data_id=key, locations=group["locations"],
                        prior_speaker_mapping="explicit speaker IDs when present, otherwise alternating Speaker 1/2")


def teleantifraud(path, options):
    """Read original TTS transcript configs; deliberately ignore training answers and labels."""
    files = sorted(path.glob("*/*/config.json")) if path.is_dir() else [path]
    if not files:
        raise ValueError(f"No */*/config.json transcripts under {path}")
    for file in files:
        record = read_json(file)
        if "audio_segments" not in record:
            raise ValueError(f"Expected original audio_segments transcript: {file}")
        dialogue = turns(record["audio_segments"])
        yield make_unit("teleantifraud", str(file.relative_to(path)) if path.is_dir() else file.name,
                        [{"kind": "call_turn", **turn} for turn in dialogue], [file],
                        truth_status="assertion_in_transcript_not_independently_verified")


LOADERS = {"rocstories": rocstories, "share": share, "msc": msc, "teleantifraud": teleantifraud}
from dialfact import loader as dialfact_loader
LOADERS["dialfact"] = dialfact_loader
AVAILABLE_DATASETS = tuple(LOADERS)


def prepare(dataset, path, options, seed, max_units, max_chars):
    units, seen_groups, seen_content = [], set(), set()
    stats = {"raw_groups": 0, "duplicate_group_or_content": 0, "empty_evidence": 0,
             "excerpted_sources": 0, "oversize_evidence_items_omitted": 0}
    if dataset == "dialfact":
        from dialfact import load_units
        source_units, survey = load_units(path, options)
        stats["dialfact_survey"] = survey
    else:
        source_units = LOADERS[dataset](path, options)
    for unit in source_units:
        stats["raw_groups"] += 1
        content_key = digest(dumps(unit["evidence"]))
        # Dedup source text as well as group identity (same story/call can have repeated exports).
        if unit["source_group_id"] in seen_groups or content_key in seen_content:
            stats["duplicate_group_or_content"] += 1
            continue
        seen_groups.add(unit["source_group_id"])
        seen_content.add(content_key)
        used, evidence = 2, []
        for item in unit["evidence"]:
            cost = len(dumps(item)) + 1
            if used + cost <= max_chars:
                evidence.append(item)
                used += cost
            else:
                stats["oversize_evidence_items_omitted"] += 1
        if not evidence:
            stats["empty_evidence"] += 1
            continue
        omitted = len(unit["evidence"]) - len(evidence)
        unit["metadata"]["evidence_scope"] = "excerpt" if omitted else "complete"
        unit["metadata"]["omitted_evidence_items"] = omitted
        stats["excerpted_sources"] += int(bool(omitted))
        unit["evidence"] = evidence
        units.append(unit)
    units.sort(key=lambda u: digest(f"{seed}:{u['source_unit_id']}"))
    stats["source_fingerprint"] = digest(dumps(units))
    stats["available_unique_units"] = len(units)
    stats["selected_units"] = min(len(units), max_units)
    return units[:max_units], stats
