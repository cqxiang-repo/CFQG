import copy
import math
import os
from pathlib import Path
from urllib.parse import urlsplit
from .schema import PROTOCOL_VERSION, CONTRACT_REVISION
from .policies import ACTION_SAMPLING
from .utils import digest, read_json

STAGES = ("initialization", "decomposition", "expansion", "feasibility", "family", "generation")


class ConfigError(ValueError):
    pass


def positive_int(value, name, allow_zero=False):
    if isinstance(value, bool) or not isinstance(value, int) or value < (0 if allow_zero else 1):
        raise ConfigError("Invalid integer: " + name)


def resolve_path(cfg, value):
    path = Path(value).expanduser()
    return path if path.is_absolute() else Path(cfg["_base_dir"]) / path


def load_config(path):
    path = Path(path).resolve()
    cfg = read_json(path)
    cfg.setdefault("limits", {"max_logical_calls_per_claim": None})
    cfg.get("generation", {}).setdefault("enabled", True)
    cfg.update(_base_dir=str(path.parent), _config_path=str(path))
    validate(cfg)
    return cfg


def validate(cfg):
    expected = {
        "dataset": {"input_path", "sample_size", "sampling_seed", "claim_field", "id_field"},
        "search": {"max_expansion_calls", "max_atomic_depth", "targets_per_expansion", "max_attempts_per_action", "action_sampling", "semantic_node_merge", "online_feasibility", "policy", "checkpoints"},
        "decomposition": {"max_calls_per_claim", "max_calls_per_node", "process_on_admission"},
        "candidates": {"include_filled_anchors", "exact_evaluation_dedup"},
        "feasibility": {"batch_size", "use_cache", "cache_path", "max_batch_retries", "split_on_failure"},
        "family": {"batch_size", "max_input_characters"}, "generation": {"enabled", "max_format_retries"}, "limits": {"max_logical_calls_per_claim"}}
    required = {"protocol_version", "contract_revision", "project", "target_language", "api", "model", "dataset", "search", "decomposition", "candidates", "feasibility", "family", "generation", "llm_sampling", "logging", "output", "random_seed", "pricing", "registry_path", "prompts_path", "assets_manifest_path", "limits"}
    if set(k for k in cfg if not k.startswith("_")) != required:
        raise ConfigError("Current config keys must match config.example.json; create a separate Current config")
    if cfg["protocol_version"] != PROTOCOL_VERSION or cfg["contract_revision"] != CONTRACT_REVISION:
        raise ConfigError("Wrong protocol/contract; use the original commit for legacy runs")
    if cfg["target_language"] != "English":
        raise ConfigError("Current challenges use English")
    try:
        for section, keys in expected.items():
            if set(cfg[section]) != keys:
                raise ConfigError("Unexpected/missing current fields in " + section)
        search = cfg["search"]
        for key in ("max_expansion_calls", "max_atomic_depth", "max_attempts_per_action"):
            positive_int(search[key], key)
        frozen = {"targets_per_expansion": 1, "semantic_node_merge": False, "online_feasibility": False}
        if any(search[k] != v for k, v in frozen.items()):
            raise ConfigError("Search preserves one-request actions and the shared budget loop")
        if search["policy"] not in ACTION_SAMPLING:
            raise ConfigError("Search policy must be random, bfs or dfs")
        if search["action_sampling"] != ACTION_SAMPLING[search["policy"]]:
            raise ConfigError("action_sampling does not match search.policy")
        checkpoints = search["checkpoints"]
        if not isinstance(checkpoints, list):
            raise ConfigError("checkpoints must be an ordered list")
        for step in checkpoints:
            positive_int(step, "checkpoint", True)
        if checkpoints != sorted(set(checkpoints)) or any(step > search["max_expansion_calls"] for step in checkpoints):
            raise ConfigError("checkpoints must be sorted, unique and within the expansion budget")
        if type(cfg["generation"]["enabled"]) is not bool:
            raise ConfigError("generation.enabled must be a boolean")
        cap = cfg["limits"]["max_logical_calls_per_claim"]
        if cap is not None:
            positive_int(cap, "logical call safety limit")
        if not cfg["generation"]["enabled"]:
            if cfg["decomposition"]["max_calls_per_claim"] < search["max_expansion_calls"] + 1:
                raise ConfigError("Search-only requires decomposition budget >= expansion budget + 1")
            for key in ("record_full_prompts", "record_raw_responses", "record_usage", "replayable_event_log"):
                if cfg["logging"].get(key) is not True:
                    raise ConfigError("Search-only requires complete logging: " + key)
        positive_int(cfg["decomposition"]["max_calls_per_claim"], "decomposition budget", True)
        if cfg["decomposition"]["max_calls_per_node"] != 1 or cfg["decomposition"]["process_on_admission"] is not True:
            raise ConfigError("Decompose each admitted proposition at most once")
        for section, key in (("dataset", "sample_size"), ("feasibility", "batch_size"), ("family", "max_input_characters"), ("family", "batch_size")):
            positive_int(cfg[section][key], section + "." + key)
        for key in ("include_filled_anchors", "exact_evaluation_dedup"):
            if type(cfg["candidates"][key]) is not bool:
                raise ConfigError("Candidate switches must be booleans")
        if cfg["candidates"]["include_filled_anchors"]:
            raise ConfigError("Filled-anchor candidates are not supported by the current protocol")
        retries=cfg["feasibility"]["max_batch_retries"]
        if type(retries) is not int or retries not in {0,1} or type(cfg["feasibility"]["split_on_failure"]) is not bool:
            raise ConfigError("Feasibility allows at most one same-batch retry and one split level")
        for seed in (cfg["random_seed"], cfg["dataset"]["sampling_seed"]):
            if type(seed) is not int:
                raise ConfigError("Seeds must be integers")
        if cfg["api"]["max_transport_retries"] != 0 or cfg["generation"]["max_format_retries"] != 0:
            raise ConfigError("No hidden retries")
        for stage in STAGES:
            if not isinstance(cfg["model"][stage], str) or not cfg["model"][stage].strip():
                raise ConfigError("Missing model ID")
            value = cfg["llm_sampling"][stage + "_temperature"]
            if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
                raise ConfigError("Invalid temperature")
            positive_int(cfg["llm_sampling"]["max_output_tokens"][stage], "output token limit")
        api = cfg["api"]
        if api["token_limit_field"] not in {"max_tokens", "max_completion_tokens", "none"}:
            raise ConfigError("Invalid token_limit_field")
        if not 0 < api["timeout_seconds"] <= 3600:
            raise ConfigError("Invalid timeout")
        if set(api["extra_body"]) & {"model", "messages", "stream", "temperature", "max_tokens", "max_completion_tokens"}:
            raise ConfigError("extra_body cannot override core request fields")
        if any(k.lower() in {"authorization", "content-type", "host"} for k in api["extra_headers"]):
            raise ConfigError("Forbidden extra header")
        for key in ("input_per_million", "output_per_million"):
            if type(cfg["pricing"][key]) not in (int, float) or not math.isfinite(cfg["pricing"][key]) or cfg["pricing"][key] < 0:
                raise ConfigError("Invalid pricing")
    except (KeyError, TypeError) as exc:
        raise ConfigError("Incomplete Current config: " + str(exc)) from exc


def api_settings(cfg, require_key=True):
    api = copy.deepcopy(cfg["api"])
    api["api_key"] = os.environ.get(api.get("api_key_env", "")) or api.get("api_key", "")
    api["base_url"] = os.environ.get(api.get("base_url_env", "")) or api["base_url"]
    parsed = urlsplit(api["base_url"])
    if parsed.scheme not in ("http", "https") or not parsed.netloc or parsed.query or parsed.fragment or parsed.username or parsed.password:
        raise ConfigError("api.base_url must be an HTTP(S) base URL without credentials/query/fragment")
    if parsed.scheme != "https" and not api.get("allow_insecure_http"):
        raise ConfigError("Use HTTPS, or explicitly enable api.allow_insecure_http for a local endpoint")
    if require_key and (not api["api_key"] or api["api_key"].startswith("SET_")):
        raise ConfigError("Fill api.api_key in config.json or set the CFQG_API_KEY environment variable")
    if require_key:
        for stage in STAGES:
            if stage == "generation" and not cfg["generation"].get("enabled", True):
                continue
            if cfg["model"][stage].startswith("SET_"):
                raise ConfigError(f"Fill model.{stage} in config.json")
    return api


def redact_config(cfg):
    result = copy.deepcopy({k: v for k, v in cfg.items() if not k.startswith("_")})
    result["api"]["api_key"] = "[REDACTED]"
    result["api"]["extra_headers"] = {k: "[REDACTED]" for k in cfg["api"]["extra_headers"]}
    # Provider-specific body values can contain tokens; these keys are never logged.
    def redact(obj):
        if isinstance(obj, dict):
            return {k: "[REDACTED]" if any(s in k.lower() for s in ("key", "token", "secret", "password", "authorization")) else redact(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [redact(x) for x in obj]
        return obj
    result["api"]["extra_body"] = redact(result["api"]["extra_body"])
    return result


def config_hash(cfg):
    return digest({"config":redact_config(cfg),"effective_extra_body_digest":digest(cfg["api"]["extra_body"])})



def validate_assets(cfg, registry, prompts):
    manifest = read_json(resolve_path(cfg, cfg["assets_manifest_path"]))
    if manifest.get("protocol_version") != PROTOCOL_VERSION or manifest.get("contract_revision") != CONTRACT_REVISION:
        raise ConfigError("Asset contract mismatch")
    if registry.contract_version != "semantic_v4" or registry.hash != manifest["registry_digest"]:
        raise ConfigError("Registry digest mismatch")
    if prompts.versions != manifest["prompt_digests"]:
        raise ConfigError("Prompt digest mismatch; explicitly version changed assets")
