"""Choose one legal action per budgeted request; BFS/DFS schedule source nodes."""
from collections import deque
from typing import Protocol

ACTION_SAMPLING = {
    "random": "uniform_over_legal_actions",
    "bfs": "fifo_by_node",
    "dfs": "lifo_by_node",
}


class SearchPolicy(Protocol):
    name: str

    def select_action(self, graph, legal_actions, history, rng): ...


class RandomPolicy:
    name = "random"

    def select_action(self, graph, legal_actions, history, rng):
        # Keep the original sorted pool and exactly one RNG choice.
        return rng.choice(legal_actions)


class FrontierPolicy:
    """Retain pending nodes, including parents whose relations are unfinished.

    GraphStore inserts admitted nodes in discovery order. A node is removed
    only after all its legal actions (including configured attempts) are spent.
    Rejected, NONE and failed requests still consume the common search budget.
    """
    def __init__(self):
        self.frontier = deque()
        self.seen = set()

    def select_action(self, graph, legal_actions, history, rng):
        new_nodes = [node_id for node_id in graph.nodes if node_id not in self.seen]
        self.seen.update(new_nodes)
        # Reverse a newly discovered DFS batch so its first node is on top:
        # an admitted proposition precedes entities from its decomposition.
        self.frontier.extend(reversed(new_nodes) if self.name == "dfs" else new_nodes)
        by_node = {}
        for action in sorted(legal_actions):
            by_node.setdefault(action[0], []).append(action)
        while self.frontier:
            node_id = self.frontier[-1] if self.name == "dfs" else self.frontier[0]
            if node_id in by_node:
                return by_node[node_id][0]
            if self.name == "dfs":
                self.frontier.pop()
            else:
                self.frontier.popleft()
        raise ValueError("No legal action remains in the search frontier")


class BFSPolicy(FrontierPolicy):
    name = "bfs"


class DFSPolicy(FrontierPolicy):
    name = "dfs"


def make_policy(name):
    policies = {"random": RandomPolicy, "bfs": BFSPolicy, "dfs": DFSPolicy}
    if name not in policies:
        raise ValueError("Unknown search policy: " + str(name))
    return policies[name]()
