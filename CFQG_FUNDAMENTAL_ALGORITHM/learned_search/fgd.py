"""FrameNet 1.7 schema completion and baseline Candidate adaptation."""
from collections import defaultdict
from dataclasses import dataclass
import json
from pathlib import Path
import re
from time import perf_counter

from cfqg.graph_store import path_text
from cfqg.schema import Candidate, OpenSlotSpec
from cfqg.utils import digest

from .contracts import CandidateContext, TechnicalError, canonical_path

ALLOWED = {"core": "Core", "peripheral": "Peripheral"}
FILTERED = {"extra-thematic", "core-unexpressed"}
FALLBACK_PROMPT = """Describe only the internal semantic frame of this node.
Reuse the central predicate when available. Return one JSON object with keys frame,
trigger and elements. The frame and trigger are strings or null. Each element has
name, type, definition and value (array of verbatim text spans, or null). Allowed
types are Core, Peripheral, Extra-thematic, and Core-Unexpressed. Include unexpressed roles
when applicable. If there is no usable frame use null and an empty elements list.
Do not propose other events, judge checkability, or decompose any role."""
FALLBACK_REVISION = digest(FALLBACK_PROMPT)


@dataclass(frozen=True)
class Instance:
    name: str
    trigger: str | None
    offset: int | None
    values: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class Element:
    name: str
    type: str
    definition: str
    value: tuple[str, ...] | None


@dataclass(frozen=True)
class Decomposition:
    frame: str | None
    trigger: str | None
    source: str
    elements: tuple[Element, ...]
    diagnostics: tuple[str, ...] = ()
    trigger_offset: int | None = None


class FSTParser:
    def __init__(self, model_path, device):
        from frame_semantic_transformer import FrameSemanticTransformer

        model_path = Path(model_path).resolve()
        if not (model_path / "config.json").is_file():
            raise FileNotFoundError(f"Install the local FST snapshot: {model_path}")
        gpu = False if device == "cpu" else int(device.partition(":")[2] or "0")
        self.model = FrameSemanticTransformer(str(model_path), use_gpu=gpu)
        self.model.setup()
        self.model.model.eval().requires_grad_(False)

    def __call__(self, text):
        import torch

        with torch.inference_mode():
            result = self.model.detect_frames(text)
        frames = []
        for frame in result.frames:
            offset = frame.trigger_location
            match = re.match(r"\w+(?:[-']\w+)*", text[offset:]) if 0 <= offset < len(text) else None
            frames.append(Instance(frame.name, match[0] if match else None, offset,
                                   tuple((fe.name, fe.text) for fe in frame.frame_elements)))
        return frames


class FrameNetLookup:
    def __init__(self, reader=None):
        if reader is None:
            from nltk.corpus import framenet
            framenet.ensure_loaded()
            reader = framenet
        self.reader = reader

    def __call__(self, name):
        if not re.fullmatch(r"[A-Za-z0-9_]+", name):
            raise LookupError(f"Invalid FrameNet name: {name}")
        frame = self.reader.frame_by_name(name)
        return {role: (fe.coreType, fe.definition) for role, fe in frame.FE.items()}


def main_frame(instances, predicate):
    frames = [frame for frame in instances if frame.name.strip()]
    if not frames:
        raise TechnicalError("no usable frame")
    predicate = (predicate or "").strip().casefold()
    if predicate:
        matching = [f for f in frames if f.trigger and f.trigger.casefold() == predicate]
        if len(matching) == 1:
            return matching[0]
    if len(frames) != 1:
        raise TechnicalError("ambiguous main frame")
    return frames[0]


def fallback_result(payload, text):
    if not isinstance(payload, dict) or set(payload) != {"frame", "trigger", "elements"}:
        raise TechnicalError("invalid fallback object")
    frame, trigger, items = (payload[k] for k in ("frame", "trigger", "elements"))
    if not isinstance(items, list) or (frame is None and (items or trigger is not None)):
        raise TechnicalError("invalid empty fallback frame")
    if frame is not None and (not isinstance(frame, str) or not frame.strip()):
        raise TechnicalError("invalid fallback frame")
    if trigger is not None and (not isinstance(trigger, str) or not trigger.strip() or trigger not in text):
        raise TechnicalError("invalid fallback trigger")
    elements, seen, diagnostics = [], set(), []
    for fe in items:
        if not isinstance(fe, dict) or set(fe) != {"name", "type", "definition", "value"}:
            raise TechnicalError("invalid fallback FE")
        name, kind, description, values = (fe[k] for k in ("name", "type", "definition", "value"))
        if not all(isinstance(x, str) and x.strip() for x in (name, kind, description)):
            raise TechnicalError("empty fallback FE field")
        if name.casefold() in seen or (values is not None and (
                not isinstance(values, list) or not values or
                not all(isinstance(s, str) and s.strip() and s in text for s in values))):
            raise TechnicalError("duplicated FE or unanchored fallback value")
        seen.add(name.casefold())
        norm = kind.strip().casefold()
        if norm in FILTERED:
            diagnostics.append(f"filtered_fe:{name}:{kind}")
        elif norm in ALLOWED:
            elements.append(Element(name, ALLOWED[norm], description,
                                    tuple(values) if values else None))
        else:
            raise TechnicalError(f"unknown fallback FE type: {kind}")
    return Decomposition(frame, trigger, "llm_fallback", tuple(elements), tuple(diagnostics))


class Decomposer:
    def __init__(self, parser, lookup, version):
        self.parser, self.lookup, self.version = parser, lookup, version
        self.cache = {}

    def decompose(self, node, fallback, trace):
        key = (node.text, node.predicate, node.kind, self.version)
        if key in self.cache:
            trace.event("fgd_cache_hit", node_id=node.id)
            return self.cache[key]
        trace.event("fgd_started", node_id=node.id)
        start = perf_counter()
        diagnostics = []
        try:
            frame = main_frame(self.parser(node.text), node.predicate)
            schema = self.lookup(frame.name)
            values = defaultdict(list)
            known_roles = {name.casefold() for name in schema}
            for role, value in frame.values:
                if role.casefold() not in known_roles:
                    diagnostics.append("unknown_fe:" + role)
                elif value.strip() and value in node.text:
                    values[role.casefold()].append(value)
                elif value.strip():
                    diagnostics.append("unanchored_fe:" + role)
            elements = []
            for name, (kind, definition) in schema.items():
                norm = kind.strip().casefold()
                if norm in ALLOWED:
                    elements.append(Element(name, ALLOWED[norm], definition,
                                            tuple(values[name.casefold()]) or None))
                elif norm in FILTERED:
                    diagnostics.append(f"filtered_fe:{name}:{kind}")
                else:
                    raise TechnicalError(f"unknown FrameNet FE type: {kind}")
            result = Decomposition(frame.name, frame.trigger, "framenet", tuple(elements),
                                   tuple(diagnostics), frame.offset)
        except (TechnicalError, LookupError, ValueError, TypeError, AttributeError, RuntimeError,
                OSError, IndexError) as exc:
            trace.event("fgd_fallback_needed", node_id=node.id, reason=str(exc))
            result = None
        finally:
            trace.event("local_inference", stage="fgd", elapsed_seconds=perf_counter()-start,
                        input_tokens=None, output_tokens=None, node_id=node.id)
        if result is None:
            result = fallback(node)
        self.cache[key] = result
        return result


def llm_fallback(llm, trace, node):
    user = json.dumps({"node": node.text, "predicate": node.predicate, "kind": node.kind},
                      ensure_ascii=False)
    response = llm.call("decomposition", FALLBACK_PROMPT, user)
    try:
        result = fallback_result(json.loads(response.text), node.text)
    except (ValueError, TypeError, KeyError) as exc:
        trace.record_parse("decomposition", response.call_id, False, error=str(exc))
        raise TechnicalError(f"FGD fallback failed: {exc}") from exc
    trace.record_parse("decomposition", response.call_id, True)
    return result


def adapt_candidates(graph, node, decomposition, step, action_id):
    path = canonical_path(graph, node.id)
    episode = path[0]["node_id"]
    specs = []
    for fe in decomposition.elements:
        known = "Extracted text: " + ", ".join(fe.value) if fe.value else "Value was not extracted"
        specs.append((OpenSlotSpec(decomposition.frame, fe.name, "frame_element",
                                   fe.definition, known), fe, "ATTRIBUTE_VALUE"))
    if node.id not in graph.initial_roots and node.kind in {"state", "situation"}:
        specs.append((OpenSlotSpec("", "event_existence", "event_existence", node.text,
                                   "Condition: " + path_text(path)), None, "EVENT_EXISTENCE"))
    previous = len(graph.slots)
    graph.add_slots(node, [spec for spec, _, _ in specs], step)
    candidates = []
    for slot, (_, fe, probe_mode) in zip(graph.slots[previous:], specs, strict=True):
        cid = "C" + slot.id[1:]
        candidate = Candidate(cid, slot.id, node.id, slot.frame_id, slot.anchor_role,
                              slot.target, slot.known_constraint, slot.origin, path,
                              node.epistemic_status, step, [cid], [slot.id])
        candidates.append(CandidateContext(candidate, node.text, episode, path[0]["text"], probe_mode,
                          decomposition.frame if fe else None, decomposition.source if fe else None,
                          fe.type if fe else None, fe.definition if fe else "", fe.value if fe else None,
                          bool(fe and fe.value), action_id))
    return candidates
