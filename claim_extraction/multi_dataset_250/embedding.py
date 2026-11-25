"""One local encoder per invocation, with text/revision-bound durable vectors."""
import json
import math
import time
import hashlib
from importlib.metadata import version
from pathlib import Path

from adapters import digest, dumps
from llm import atomic_json


def normalize(vector):
    vector = [float(x) for x in vector]
    norm = math.sqrt(sum(x*x for x in vector))
    if not vector or not all(math.isfinite(x) for x in vector) or not math.isfinite(norm) or norm == 0:
        raise ValueError("Invalid embedding vector")
    return [x / norm for x in vector]


def is_commit(value):
    return isinstance(value, str) and len(value) == 40 and all(c in "0123456789abcdef" for c in value)


def resolve_model_reference(settings):
    """Pin BEFORE loading; do not depend on Transformers' private _commit_hash."""
    name, requested = settings["embedding_model"], settings["embedding_revision"]
    if Path(name).is_dir():
        return name, None, True, "local_directory"
    from huggingface_hub import HfApi, try_to_load_from_cache
    cached = try_to_load_from_cache(name, "config.json", revision=requested or "main")
    revision = requested if is_commit(requested) else None
    if isinstance(cached, str):
        snapshot = Path(cached).parent
        cached_revision = snapshot.name if snapshot.parent.name == "snapshots" and is_commit(snapshot.name) else None
        if revision and cached_revision and revision != cached_revision:
            raise RuntimeError("HF cache snapshot does not match the requested embedding revision")
        revision = revision or cached_revision
        # Local loading also prevents an unnecessary background checkpoint conversion
        # or a second multi-GB weights download for an already usable snapshot.
        has_weights = any(snapshot.glob("*.bin")) or any(snapshot.glob("*.safetensors")) or any(snapshot.glob("*.index.json"))
        if cached_revision and has_weights:
            return str(snapshot), revision, True, "hf_cache_snapshot"
    if not revision:
        if settings["local_files_only"]:
            raise RuntimeError("No cached embedding commit is available for this revision; use an existing snapshot or download it first")
        try:
            revision = HfApi().model_info(name, revision=requested or "main").sha
        except Exception as exc:
            raise RuntimeError(f"Cannot resolve embedding revision before loading ({type(exc).__name__}); use a cached snapshot or pin a commit") from None
        if not is_commit(revision):
            raise RuntimeError("HF Hub did not return an immutable embedding commit SHA")
    return name, revision, settings["local_files_only"], "hub_pinned_revision"


class LocalEncoder:
    def __init__(self, settings):
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError:
            raise RuntimeError("Semantic dedup is enabled. Install: python -m pip install -r requirements-semantic.txt") from None
        model_reference, revision, local_only, origin = resolve_model_reference(settings)
        self.load_origin = origin
        self.model = SentenceTransformer(model_reference, revision=None if origin != "hub_pinned_revision" else revision,
            device=settings["device"], local_files_only=local_only)
        local_fingerprint = None
        local_path = Path(settings["embedding_model"])
        if local_path.is_dir():
            files = []
            for path in sorted(p for p in local_path.rglob("*") if p.is_file()):
                hasher = hashlib.sha256()
                with path.open("rb") as handle:
                    for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                        hasher.update(chunk)
                files.append([str(path.relative_to(local_path)), hasher.hexdigest()])
            local_fingerprint = digest(dumps(files))
        if not revision and not local_fingerprint:
            raise RuntimeError("Embedding identity could not be established from a commit or local files")
        dimension_getter = getattr(self.model, "get_embedding_dimension", None)
        if dimension_getter is None:
            dimension_getter = self.model.get_sentence_embedding_dimension
        self.metadata = {"model": settings["embedding_model"], "requested_revision": settings["embedding_revision"],
            "resolved_revision": revision, "local_model_fingerprint": local_fingerprint, "device": settings["device"],
            "sentence_transformers_version": version("sentence-transformers"), "numpy_version": version("numpy"),
            "dimensions": dimension_getter(), "max_seq_length": self.model.max_seq_length}
        self.batch_size = settings["embedding_batch_size"]
        print(f"[embedding] {settings['embedding_model']} revision={revision or local_fingerprint} source={origin}", flush=True)

    def encode(self, texts):
        return self.model.encode(texts, batch_size=self.batch_size, normalize_embeddings=True,
                                 convert_to_numpy=True, show_progress_bar=False)


class VectorCache:
    def __init__(self, directory, encoder):
        self.directory, self.encoder = directory, encoder
        self.identity = digest(dumps(encoder.metadata))
        self.memory = {}
        self.metrics_path = directory / "encoding_metrics.json"
        self.metrics = {"encoded_texts": 0, "encoding_seconds": 0.0, "disk_cache_hits": 0, "memory_cache_hits": 0}
        if self.metrics_path.exists():
            try:
                saved = json.loads(self.metrics_path.read_text(encoding="utf-8"))
                metrics = saved["metrics"]
                if saved.get("identity") == self.identity and all(
                    isinstance(metrics.get(k), (int, float)) and math.isfinite(metrics[k]) and metrics[k] >= 0
                    for k in self.metrics):
                    self.metrics.update(metrics)
            except (OSError, ValueError, KeyError, TypeError):
                pass

    def key(self, text):
        return digest(dumps([self.identity, text]))

    def ensure(self, texts):
        missing = []
        for text in dict.fromkeys(texts):
            key = self.key(text)
            if key in self.memory:
                self.metrics["memory_cache_hits"] += 1
                continue
            path = self.directory / (key + ".json")
            try:
                saved = json.loads(path.read_text(encoding="utf-8"))
                if saved["identity"] != self.identity or saved["text"] != text:
                    raise ValueError("Vector cache contract mismatch")
                if saved.get("vector_sha256") != digest(dumps(saved["vector"])):
                    raise ValueError("Vector cache checksum mismatch")
                normalize(saved["vector"])  # validate without changing cached float values
                vector = [float(x) for x in saved["vector"]]
                if abs(sum(x*x for x in vector) - 1) > 1e-5:
                    raise ValueError("Cached vector is not normalized")
                if len(vector) != self.encoder.metadata["dimensions"]:
                    raise ValueError("Vector dimensions mismatch")
                self.memory[key] = vector
                self.metrics["disk_cache_hits"] += 1
            except (OSError, ValueError, KeyError, TypeError):
                missing.append(text)
        if missing:
            start = time.perf_counter()
            vectors = self.encoder.encode(missing)
            elapsed = time.perf_counter() - start
            if len(vectors) != len(missing):
                raise ValueError("Encoder row count mismatch")
            for text, vector in zip(missing, vectors):
                vector = normalize(vector)
                if len(vector) != self.encoder.metadata["dimensions"]:
                    raise ValueError("Encoder dimension mismatch")
                key = self.key(text)
                atomic_json(self.directory / (key + ".json"),
                            {"identity": self.identity, "text": text, "vector": vector,
                             "vector_sha256": digest(dumps(vector))})
                self.memory[key] = vector
            self.metrics["encoded_texts"] += len(missing)
            self.metrics["encoding_seconds"] += elapsed
        atomic_json(self.metrics_path, {"identity": self.identity, "embedding": self.encoder.metadata, "metrics": self.metrics})

    def vector(self, text):
        self.ensure([text])
        return self.memory[self.key(text)]


def similarities(vectors, vector):
    if not vectors:
        return []
    try:
        import numpy as np
        return (np.asarray(vectors, dtype=np.float32) @ np.asarray(vector, dtype=np.float32)).tolist()
    except ImportError:
        return [sum(x*y for x, y in zip(previous, vector)) for previous in vectors]
