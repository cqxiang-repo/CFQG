"""Reported usage is evidence; missing usage never means a zero cost."""


def usage_numbers(usage):
    usage = usage if isinstance(usage, dict) else {}
    raw_in = usage.get("prompt_tokens", usage.get("input_tokens"))
    raw_out = usage.get("completion_tokens", usage.get("output_tokens"))
    valid = lambda value: type(value) is int and value >= 0
    input_tokens = raw_in if valid(raw_in) else 0
    output_tokens = raw_out if valid(raw_out) else 0
    complete = valid(raw_in) and valid(raw_out)
    raw_total = usage.get("total_tokens", input_tokens + output_tokens if complete else None)
    complete = complete and valid(raw_total)
    reported = raw_total if valid(raw_total) else input_tokens + output_tokens
    return {"input_tokens": input_tokens, "output_tokens": output_tokens,
            "total_tokens": reported, "complete": complete}


def cost_view(totals):
    missing = totals.get("usage_missing_calls", 0)
    reported = totals.get("total_tokens", 0)
    return {"reported_input_tokens": totals.get("input_tokens", 0),
            "reported_output_tokens": totals.get("output_tokens", 0),
            "reported_total_tokens": reported,
            "total_tokens": None if missing else reported,
            "usage_missing_calls": missing, "tokens_complete": not bool(missing),
            "llm_calls": totals.get("calls", 0),
            "latency_seconds": totals.get("latency_seconds", 0.0),
            "estimated_cost": totals.get("estimated_cost")}


def totals_delta(after, before):
    keys = ("calls", "api_requests", "failed_calls", "input_tokens", "output_tokens",
            "total_tokens", "usage_missing_calls", "latency_seconds")
    delta = {key: after.get(key, 0) - before.get(key, 0) for key in keys}
    if any(value < -1e-7 for value in delta.values()):
        raise ValueError("Cumulative search cost decreased")
    delta["calls_by_stage"] = {key: value - before.get("calls_by_stage", {}).get(key, 0)
                               for key, value in after.get("calls_by_stage", {}).items()}
    return delta
