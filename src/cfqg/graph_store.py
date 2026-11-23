from .schema import Candidate, Edge, Node, Slot, plain
from .utils import has_span, normalize
from difflib import SequenceMatcher


class GraphStore:
    def __init__(self):
        self.nodes: dict[str, Node] = {}
        self.edges: list[Edge] = []
        self.slots: list[Slot] = []
        self.decompositions: dict = {}
        self.initial_roots: list[str] = []
        self.discovery_order: list[tuple[str, str]] = []

    def add_node(self, **kwargs):
        node = Node(id=f"N{len(self.nodes) + 1}", **kwargs)
        text_key=normalize(node.text).rstrip(".。")
        for previous in self.nodes.values():
            if previous.kind != node.kind:
                continue
            previous_key=normalize(previous.text).rstrip(".。")
            if previous_key == text_key:
                node.duplicate_exact.append(previous.id)
            elif SequenceMatcher(None, previous_key, text_key).ratio() >= 0.9:
                node.potential_duplicate.append(previous.id)
        self.nodes[node.id] = node
        self.discovery_order.append(("node", node.id))
        return node

    def add_edge(self, source, target, relation, edge_type, step):
        edge = Edge(source, target, relation, edge_type, step)
        self.edges.append(edge)
        return edge

    def add_slots(self, node, elements, step):
        for fe in elements:
            if fe.status in {"partial", "unresolved"}:
                slot = Slot(f"S{len(self.slots) + 1}", node.id, fe.role, fe.meaning, fe.status, fe.value, step)
                self.slots.append(slot)
                self.discovery_order.append(("slot", slot.id))

    def path(self, node_id):
        # Creation edges form a forest. Initial structural links do not change provenance.
        incoming = {e.target_id: e for e in self.edges if e.edge_type in {"atomic", "entity_reference"}}
        chain, seen, current = [], set(), node_id
        while current in incoming:
            if current in seen:
                raise ValueError("Cycle in creation path")
            seen.add(current)
            edge = incoming[current]
            chain.append({"relation": edge.relation, "edge_type": edge.edge_type, "node_id": current, "text": self.nodes[current].text})
            current = edge.source_id
        root = {"node_id": current, "text": self.nodes[current].text, "relation": None}
        return [root] + list(reversed(chain))

    def candidates(self, config):
        result = []
        slots = {s.id: s for s in self.slots}
        for kind, item_id in self.discovery_order:
            if kind == "node":
                node = self.nodes[item_id]
                if self.initial_roots and node.id == self.initial_roots[0] and config["exclude_primary_root"]:
                    continue
                if node.id in self.initial_roots[1:] and not config["include_other_initial_roots"]:
                    continue
                result.append(Candidate(f"C{len(result) + 1}", "node", node.text, node.id, self.path(node.id), node.created_at_step))
            else:
                slot = slots[item_id]
                path = self.path(slot.source_node_id) + [{"relation": "core_fe_slot", "role": slot.role, "meaning": slot.meaning, "value_hint": slot.value_hint}]
                text = f"{slot.role}: {slot.meaning}"
                if slot.value_hint:
                    text += f" (explicit partial value: {slot.value_hint})"
                result.append(Candidate(f"C{len(result) + 1}", "slot", text, slot.source_node_id, path, slot.created_at_step, slot.id))
        if config.get("include_filled_anchors"):
            for nid, decomposition in self.decompositions.items():
                node = self.nodes[nid]
                for raw in decomposition["core_fes"]:
                    fe = plain(raw)
                    if fe["status"] == "filled" and fe["value"] and has_span(node.text, fe["value"]):
                        result.append(Candidate(f"C{len(result)+1}", "contrastable_anchor", f"{fe['role']}: {fe['meaning']} (asserted value: {fe['value']})", nid,
                            self.path(nid) + [{"relation":"contrastable_anchor", "role":fe["role"], "value":fe["value"]}],
                            node.created_at_step, anchor_value=fe["value"]))
        if config.get("direct_claim_targets"):
            for nid in self.initial_roots:
                if not any(c.source_node_id == nid for c in result):
                    node = self.nodes[nid]
                    result.append(Candidate(f"C{len(result)+1}", "direct_claim_anchor", node.text, nid, self.path(nid), 0))
        for candidate in result:
            node = self.nodes[candidate.source_node_id]
            candidate.epistemic_status = node.epistemic_status
            candidate.modality = node.modality[:]
            candidate.semantic_status = node.semantic_status
            candidate.claim_context_relations = self.claim_context_relations()
            candidate.provenance = [{"candidate_id":candidate.id,"source_node_id":candidate.source_node_id,"path":candidate.discovery_path}]
            candidate.source_candidate_ids = [candidate.id]
            candidate.duplicate_exact = node.duplicate_exact[:]
        return result

    def claim_context_relations(self):
        return [{**plain(e), "source_text":self.nodes[e.source_id].text, "target_text":self.nodes[e.target_id].text}
                for e in self.edges if e.edge_type == "initial_structural"]

    def snapshot(self):
        return plain({"nodes": list(self.nodes.values()), "edges": self.edges, "slots": self.slots,
                      "decompositions": self.decompositions, "initial_roots": self.initial_roots,
                      "discovery_order": self.discovery_order})

    @classmethod
    def from_snapshot(cls, data):
        graph = cls()
        graph.nodes = {n["id"]: Node(**n) for n in data["nodes"]}
        graph.edges = [Edge(**e) for e in data["edges"]]
        graph.slots = [Slot(**s) for s in data["slots"]]
        graph.decompositions = data["decompositions"]
        graph.initial_roots = data["initial_roots"]
        graph.discovery_order = [tuple(x) for x in data["discovery_order"]]
        return graph


def path_text(path):
    text = path[0]["text"]
    for part in path[1:]:
        if part["relation"] == "contrastable_anchor":
            text += f" --contrastable_anchor:{part['role']}--> {part['value']}"
        elif part["relation"] == "core_fe_slot":
            text += f" --core_fe:{part['role']}--> {part['meaning']}"
            if part.get("value_hint"):
                text += f" (value hint: {part['value_hint']})"
        else:
            text += f" --{part['relation']}--> {part['text']}"
    return text
