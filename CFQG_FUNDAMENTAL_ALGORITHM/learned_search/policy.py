"""Novelty ranking, near-score diversity and fixed-interval exploration."""
from math import isfinite, sqrt

from .contracts import TechnicalError


def select_action(scores, history, step, rng, delta, explore_every, policy="afit"):
    if not scores:
        raise TechnicalError("Cannot select from an empty pool")
    actions = [tuple(s["action"]) for s in scores]
    if len(set(actions)) != len(actions):
        raise TechnicalError("Duplicate scored action")
    if policy == "random" or (explore_every and step % explore_every == 0):
        selected = rng.choice(sorted(actions))
        return selected, {"mode": "uniform_random" if policy == "random" else "scheduled_exploration",
                          "eligible_count": len(actions), "selection_probability": 1 / len(actions)}
    if any(not isfinite(s["novelty"]) or not 0 <= s["novelty"] <= 1 for s in scores):
        raise TechnicalError("Non-finite or invalid novelty score")
    maximum = max(s["novelty"] for s in scores)
    near = [s for s in scores if s["novelty"] >= maximum - delta]

    def diversity(direction):
        if not history:
            return 0.0
        return 1 - max(max(0.0, min(1.0, (1 + sum(
            a * b for a, b in zip(direction, past, strict=True))) / 2)) for past in history)

    ranked = [(diversity(s["direction"]), s) for s in near]
    difference, best = min(ranked, key=lambda pair: (-pair[0], -pair[1]["novelty"],
                                                     tuple(pair[1]["action"])))
    return tuple(best["action"]), {"mode": "near_top_diversity" if len(near) > 1 else "probability_top",
                                   "highest_novelty": maximum, "selected_diversity": difference,
                                   "near_top": [s["action"] for s in near]}
