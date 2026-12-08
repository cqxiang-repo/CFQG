"""Use local FST detections and FrameNet FE definitions, with no remote stage."""
from collections import defaultdict
from itertools import zip_longest
from pathlib import Path
import re
from time import perf_counter

from cfqg.co_explore_v03.fgd import configured_fgd
from cfqg.utils import digest


class LocalFGD:
    def __init__(self, parser=None, lookup=None, *, version=None, mode="fake", reason=None):
        self.parser, self.lookup = parser, lookup
        self.version, self.mode, self.reason = version, mode, reason
        self.cache = {}
        self.setup_seconds = 0.0

    def describe(self):
        return dict(mode=self.mode, model_version=self.version, remote_fallback=False,
                    setup_seconds=self.setup_seconds, reason=self.reason)

    def extract(self, text, limit):
        if self.parser is None:
            return dict(status={"off": "fgd_disabled", "unavailable": "fgd_unavailable"}[self.mode],
                        frames=[], slots=[], errors=[self.reason] if self.reason else [], cached=False, seconds=0.0)
        if re.search(r"[\u3400-\u9fff]", text):
            return dict(status="fgd_unsupported_language", frames=[], slots=[],
                        errors=["Local FrameNet analysis expects English node text."], cached=False, seconds=0.0)
        key = self.version, text, limit
        if key in self.cache:
            return dict(self.cache[key], cached=True, seconds=0.0)
        start = perf_counter()
        frames, errors, slots = [], [], []
        try:
            frames, slots, errors = self._frames_and_slots(text, limit)
            status = "fgd_ok" if slots else "fgd_empty"
            if errors:
                status = "fgd_partial" if slots else "fgd_error"
        except Exception as exc:
            status = "fgd_error"
            errors.append(f"{type(exc).__name__}: {exc}")
        result = dict(status=status, frames=frames, slots=slots, errors=errors, cached=False,
                      seconds=perf_counter() - start)
        self.cache[key] = result
        return result

    def _frames_and_slots(self, text, limit):
        detected, schemas, errors = [], {}, []
        for hit in self.parser(text):
            detected.append({"frame": hit.name, "trigger": hit.trigger, "offset": hit.offset})
            if hit.name in schemas:
                continue
            try:
                schemas[hit.name] = self.lookup(hit.name) or {}
            except Exception as exc:
                schemas[hit.name] = {}
                errors.append(f"{hit.name}: {type(exc).__name__}: {exc}")
        by_tier = {"core": defaultdict(list), "peripheral": defaultdict(list)}
        for frame, schema in schemas.items():
            for fe, (kind, definition) in sorted(schema.items()):
                tier = kind.casefold()
                if tier in by_tier and definition.strip():
                    by_tier[tier][frame].append(dict(frame=frame, fe=fe, fe_type=tier,
                        definition=definition.strip(), source="framenet", model_version=self.version))
        ordered = [
            slot for frames in by_tier.values()
            for group in zip_longest(*frames.values()) for slot in group if slot is not None
        ]
        return detected, ordered[:limit], errors


def configure(config):
    if not config.enabled:
        return LocalFGD(mode="off")
    start = perf_counter()
    try:
        if not config.fst_path or not config.nltk_data:
            raise FileNotFoundError("Set both fgd.fst_path and fgd.nltk_data to local asset directories.")
        path = Path(config.fst_path)
        files = {p.name: p.stat().st_size for p in path.iterdir() if p.is_file()}
        if (not {"config.json", "tokenizer_config.json"} <= files.keys()
                or not {"pytorch_model.bin", "model.safetensors"}.intersection(files)
                or not {"spiece.model", "tokenizer.json"}.intersection(files)):
            raise FileNotFoundError("Incomplete local FST weight or tokenizer snapshot.")
        adapter = configured_fgd(config)
        metadata = path / "cfqg_asset.json"
        version = digest({"adapter": adapter.version, "asset_files": files,
                          "asset_metadata": metadata.read_text(encoding="utf-8") if metadata.is_file() else None})
        local = LocalFGD(adapter.parser, adapter.lookup, version=version, mode="real_local")
    except Exception as exc:
        local = LocalFGD(mode="unavailable", reason=f"{type(exc).__name__}: {exc}")
    local.setup_seconds = perf_counter() - start
    return local
