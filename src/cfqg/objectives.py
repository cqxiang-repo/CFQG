OBJECTIVES = {"identity", "veracity"}
PROTOCOLS = {"legacy_v1", "objective_v2"}


def resolve_objective(record, cfg):
    key = "verification_objective" if "verification_objective" in record else cfg.get("dataset", {}).get("objective_field", "verification_objective")
    if key in record:
        objective, source = record[key], "record"
    else:
        objective, source = cfg.get("dataset", {}).get("default_verification_objective"), "explicit_config_default"
    if objective not in OBJECTIVES:
        raise ValueError("verification_objective must be explicit identity/veracity (record or configured default)")
    if cfg.get("protocol_version", "legacy_v1") == "legacy_v1" and objective != "identity":
        raise ValueError("legacy_v1 supports identity only; use objective_v2 for veracity")
    return objective, source
