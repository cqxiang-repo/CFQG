from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import re
import subprocess

from cfqg.config import api_settings, load_config
from cfqg.prompts import PromptLibrary
from cfqg.registry import Registry
from cfqg.utils import digest, read_json

from . import BASELINE, VERSION
from .contracts import DATA_CONTRACTS
from .families import IFM_PROMPT_VERSION, IFM_REVISION
from .fgd import FALLBACK_REVISION

HERE = Path(__file__).resolve().parent
DEFAULT = HERE / "configs" / "pilot.v2.json"
FGD_IFM_STAGES = ("decomposition", "family")


def files_hash(paths):
    h = sha256()
    for path in sorted(paths):
        h.update(path.name.encode())
        h.update(path.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def code_revision():
    result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=HERE, capture_output=True,
                            text=True, check=False) if (HERE.parent.parent / ".git").exists() else None
    return {"git_head": result.stdout.strip() if result and result.returncode == 0 else None,
            "learned_source_sha256": files_hash(HERE.glob("*.py"))}


class Settings:
    def __init__(self, path=DEFAULT):
        path = Path(path).resolve()
        self.data = d = read_json(path)
        self.path = path
        if d["version"] != VERSION:
            raise ValueError("Unexpected learned-search configuration version")
        if type(d.setdefault("ifm_format_retry", True)) is not bool:
            raise ValueError("ifm_format_retry must be a boolean")
        s, limits = d["search"], d["limits"]
        for k, value in {**limits, **s}.items():
            if k in {"near_top_delta", "challenge_enabled", "policy"}:
                continue
            if type(value) is not int or value < 0:
                raise ValueError(f"Expected nonnegative configuration value for {k}")
        if (s["max_atomic_depth"] < 1 or s["max_attempts_per_action"] < 1 or
                s["max_fgd_nodes"] < 1 + s["max_expansions"] or
                s["max_attempts_per_action"] != 1 or not 0 <= s["near_top_delta"] <= 1 or
                min(limits.values()) < 1 or s["policy"] not in {"afit", "random"} or
                type(s["challenge_enabled"]) is not bool or (s["challenge_enabled"] and s["challenge_k"] < 1)):
            raise ValueError("Incompatible search or safety limits")
        if (set(d["split"]["fractions"]) != {"train", "validation", "test"} or
                min(d["split"]["fractions"].values()) <= 0 or
                abs(sum(d["split"]["fractions"].values()) - 1.0) > 1e-8):
            raise ValueError("Expected positive fractions for train/validation/test summing to 1")
        base_path = self.resolve(d["baseline_config"])
        self.baseline = b = deepcopy(load_config(base_path))
        for stage, name in d["api_models"].items():
            if stage not in b["model"]:
                raise ValueError(f"Unknown baseline stage {stage}")
            b["model"][stage] = name
        b["logging"]["console_progress"] = False
        b["limits"]["max_logical_calls_per_claim"] = limits["max_calls"]
        b["generation"]["enabled"] = s["challenge_enabled"]
        b["search"].update(max_expansion_calls=s["max_expansions"],
                           max_atomic_depth=s["max_atomic_depth"],
                           max_attempts_per_action=s["max_attempts_per_action"])
        b["decomposition"]["max_calls_per_claim"] = s["max_fgd_nodes"]
        self.fgd_ifm_provider = None
        if d.get("fgd_ifm_provider"):
            self.fgd_ifm_provider = self.load_fgd_ifm_provider(self.resolve(d["fgd_ifm_provider"]))
            for stage in FGD_IFM_STAGES:
                b["model"][stage] = self.fgd_ifm_provider["model"][stage]
        if b["search"]["targets_per_expansion"] != 1 or b["search"]["semantic_node_merge"]:
            raise ValueError("Pilot expects the archived one-tail, no-merge Registry contract")
        self.registry = Registry(BASELINE / "config" / "atomic_registry.json")
        self.prompts = PromptLibrary(BASELINE / "prompts")
        self.prompts.versions["decomposition"] = FALLBACK_REVISION
        self.prompts.versions["family"] = IFM_REVISION
        if (min(d["replay"].values()) < 1 or d["afit"]["score_chunk_size"] < 1 or
                min(d["train"][k] for k in ("batch_size", "epochs", "patience")) < 1):
            raise ValueError("Positive replay, AFIT chunk and training limits are required")
        self.code = code_revision()

    def resolve(self, path):
        return (self.path.parent / path).resolve()

    def asset(self, name):
        return self.resolve(self.data["assets"][name]["path"])

    def load_fgd_ifm_provider(self, path):
        provider = read_json(path)
        if (not isinstance(provider, dict) or set(provider) != {"base_url", "api_key", "api_key_env", "model"}
                or not all(isinstance(value, str) for value in provider.values())
                or not provider["model"].strip()):
            raise ValueError(f"Invalid FGD/IFM provider configuration: {path}")
        cfg = deepcopy(self.baseline)
        cfg["api"].update(base_url=provider["base_url"], api_key=provider["api_key"],
                          api_key_env=provider["api_key_env"], base_url_env="",
                          allow_insecure_http=False, extra_body={}, extra_headers={}, token_limit_field="max_tokens")
        for stage in FGD_IFM_STAGES:
            cfg["model"][stage] = provider["model"]
        api_settings(cfg, require_key=False)
        return cfg

    def manifest(self, mock):
        d = deepcopy(self.data)
        d.pop("allow_real_api", None)
        d.pop("api_models", None)
        providers = {}
        if self.fgd_ifm_provider and not mock:
            api = api_settings(self.fgd_ifm_provider, require_key=False)
            providers = {stage: {"base_url": api["base_url"], "model": self.baseline["model"][stage]}
                         for stage in FGD_IFM_STAGES}
        return {"mode": "mock" if mock else "real", "config": d, "code": self.code,
                "environment_version": self.environment(mock), "data_contracts": DATA_CONTRACTS.copy(),
                "stage_api_providers": providers}

    def semantic_contract(self, mock):
        d = self.data
        b = self.baseline
        api = api_settings(b, require_key=False)
        api_contract = {"endpoint": None if mock else api["base_url"],
                        "extra_body_digest": digest(api["extra_body"]),
                        "extra_headers_digest": digest(api["extra_headers"]),
                        "token_limit_field": api["token_limit_field"], "send_temperature": api["send_temperature"]}
        if self.fgd_ifm_provider and not mock:
            alternate = api_settings(self.fgd_ifm_provider, require_key=False)
            api_contract["fgd_ifm_provider"] = {"endpoint": alternate["base_url"], "stages": FGD_IFM_STAGES,
                                                "token_limit_field": alternate["token_limit_field"],
                                                "send_temperature": alternate["send_temperature"]}
        learned = ("contracts", "fgd", "families", "runtime", "projection", "replay") + (("mock",) if mock else ())
        return {"version": VERSION, "candidate_contract": "core-peripheral-plus-nonroot-proposition-v1",
                "mock": mock, "registry": self.registry.hash,
                "baseline_semantics": files_hash(BASELINE.joinpath("src", "cfqg", f + ".py") for f in
                    ("initialize", "admission", "expand", "entities", "graph_store", "parsers",
                     "registry", "schema", "llm_client", "prompts", "utils")),
                "learned_semantics": files_hash(HERE / f"{module}.py" for module in learned),
                "online_graph": "initialization-and-admitted-atomic",
                "legal_action_config": {key: d["search"][key] for key in
                                        ("max_atomic_depth", "max_attempts_per_action")},
                "prompt_input_caps": {key: d["limits"][key] for key in
                                      ("max_input_characters", "ifm_input_characters")},
                "prompts": self.prompts.versions, "model": b["model"], "sampling": b["llm_sampling"],
                "api": api_contract,
                "fst": {k: v for k, v in d["assets"]["fst"].items() if k != "path"},
                "framenet": d["assets"]["framenet_release"], "ifm_prompt_version": IFM_PROMPT_VERSION,
                "ifm": IFM_REVISION, "ifm_format_retry": d["ifm_format_retry"]}

    def environment(self, mock):
        return digest(self.semantic_contract(mock))

    def guard_real(self, confirmed):
        if not confirmed or not self.data["allow_real_api"]:
            raise ValueError("Real API requires --real and allow_real_api=true in the local config")
        api = api_settings(self.baseline)
        if api["token_limit_field"] not in {"max_tokens", "max_completion_tokens"}:
            raise ValueError("A supported output token limit is required")
        forbidden = {"model", "messages", "stream", "max_tokens", "max_completion_tokens"}
        if (forbidden & api["extra_body"].keys() or api["allow_insecure_http"] or
                not api["base_url"].startswith("https://")):
            raise ValueError("Invalid API override or insecure endpoint")
        if self.fgd_ifm_provider:
            alternate = api_settings(self.fgd_ifm_provider, require_key=False)
            if not alternate["api_key"].strip() or alternate["api_key"].startswith("SET_"):
                raise ValueError(f"Set api_key in {self.data['fgd_ifm_provider']} or set {alternate['api_key_env']}")
        models = self.baseline["model"]
        for stage in ("initialization", "decomposition", "expansion", "family", "generation"):
            if not models[stage].strip() or models[stage].startswith("SET_"):
                raise ValueError(f"Configure the real model for {stage}")
        if any(type(v) is not int or v < 1 for v in
               self.baseline["llm_sampling"]["max_output_tokens"].values()):
            raise ValueError("Positive generation token caps required")


def download_assets(settings, selection, confirmed):
    if not confirmed:
        raise ValueError("Model/data downloads require --confirm-download")
    for name in selection:
        if name == "framenet":
            from .corpus_assets import install_corpora

            install_corpora(settings.resolve(settings.data["assets"]["nltk_data"]))
            continue
        from huggingface_hub import snapshot_download

        cfg = settings.data["assets"][name]
        if not re.fullmatch(r"[0-9a-f]{40}", cfg["revision"]):
            raise ValueError(f"Pin a full Hugging Face revision for {name}")
        path = settings.asset(name)
        snapshot_download(repo_id=cfg["repo"], revision=cfg["revision"], local_dir=str(path),
                          allow_patterns=["*.json", "*.safetensors", "*.model", "vocab.txt",
                                          "spiece.model", "special_tokens_map.json",
                                          *([] if name == "encoder" else ["pytorch_model.bin"])],
                          ignore_patterns=["onnx/*", "openvino/*"])
        from cfqg.utils import write_json
        write_json(path / "cfqg_asset.json", {"repo": cfg["repo"], "revision": cfg["revision"]})


def require_asset(settings, name):
    cfg = settings.data["assets"][name]
    path = settings.asset(name)
    if not (path / "cfqg_asset.json").is_file() or read_json(path / "cfqg_asset.json") != {
            "repo": cfg["repo"], "revision": cfg["revision"]}:
        raise ValueError(f"Missing local {name} snapshot or mismatched revision: {path}")
    return path
