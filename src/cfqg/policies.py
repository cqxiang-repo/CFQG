"""Policies select one legal (node, relation) action, never generate a whole frontier."""
from typing import Protocol


class SearchPolicy(Protocol):
    name: str

    def select_action(self, graph, legal_actions, history, rng): ...


class RandomPolicy:
    name = "random"

    def select_action(self, graph, legal_actions, history, rng):
        # Sorted legal_actions and exactly one choice preserve V1's RNG transition.
        return rng.choice(legal_actions)


def make_policy(name):
    if name != "random":
        raise ValueError("Only random is implemented; future policies must share this action/budget loop")
    return RandomPolicy()
