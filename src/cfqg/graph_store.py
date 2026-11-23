from .schema import Candidate, Edge, Node, Slot, plain
from .utils import has_span, normalize
from difflib import SequenceMatcher
from copy import deepcopy
from .entities import detect_modality
from .scope import inherited_scopes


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
        if edge_type in {"atomic", "entity_reference"}:
            parent, child = self.nodes[source], self.nodes[target]
            child.epistemic_status = "hypothetical" if edge_type == "atomic" else parent.epistemic_status
            if not child.inherited_scope:
                child.inherited_scope = inherited_scopes(parent, relation, child)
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

    def source_origin(self, node):
        incoming = next((e for e in self.edges if e.target_id == node.id and e.edge_type in {"atomic", "entity_reference"}), None)
        return {"source_node_id": node.id, "creation_ref": node.creation_ref,
                "creation_edge_type": incoming.edge_type if incoming else "initialization" if node.id in self.initial_roots else "unlinked",
                "relation": incoming.relation if incoming else None,
                "parent_node_id": incoming.source_id if incoming else None,
                "claim_root_id": self.path(node.id)[0]["node_id"],
                "claim_asserted_source": self.value_status(node) == "claim_asserted_value"}

    def value_status(self, node):
        path = self.path(node.id)
        asserted = node.epistemic_status == "asserted" and path[0]["node_id"] in self.initial_roots and not any(p.get("edge_type") == "atomic" for p in path)
        return "claim_asserted_value" if asserted else "hypothetical_value" if node.epistemic_status == "hypothetical" else "unverified_value"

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
                origin = self.source_origin(node)
                source_type = ("hypothetical_node" if origin["creation_edge_type"] == "atomic" else
                               "entity_reference" if origin["creation_edge_type"] == "entity_reference" else
                               "direct_claim_anchor" if node.id in self.initial_roots else "hypothetical_node" if node.epistemic_status == "hypothetical" else "asserted_node")
                mechanism = "claim_aspect_extraction" if source_type == "direct_claim_anchor" else "entity_aspect_extraction" if source_type == "entity_reference" else "node_target_extraction"
                result.append(Candidate(f"C{len(result) + 1}", "node", node.text, node.id, self.path(node.id), node.created_at_step,
                                        source_type=source_type, test_mechanism=mechanism))
            else:
                slot = slots[item_id]
                path = self.path(slot.source_node_id) + [{"relation": "core_fe_slot", "role": slot.role, "meaning": slot.meaning, "value_hint": slot.value_hint, "value_status": self.value_status(self.nodes[slot.source_node_id]) if slot.value_hint else None}]
                text = f"{slot.role}: {slot.meaning}"
                if slot.value_hint:
                    text += f" (partial value hint, {self.value_status(self.nodes[slot.source_node_id])}: {slot.value_hint})"
                result.append(Candidate(f"C{len(result) + 1}", "slot", text, slot.source_node_id, path, slot.created_at_step, slot.id,
                                        source_type=f"{slot.status}_slot", test_mechanism="slot_value_contrast",
                                        value_status=self.value_status(self.nodes[slot.source_node_id]) if slot.value_hint else None))
        if config.get("include_filled_anchors"):
            for nid, decomposition in self.decompositions.items():
                node = self.nodes[nid]
                for raw in decomposition["core_fes"]:
                    fe = plain(raw)
                    if fe["status"] == "filled" and fe["value"] and has_span(node.text, fe["value"]):
                        value_status = self.value_status(node)
                        result.append(Candidate(f"C{len(result)+1}", "contrastable_anchor", f"{fe['role']}: {fe['meaning']} ({value_status} within source scope: {fe['value']})", nid,
                            self.path(nid) + [{"relation":"contrastable_anchor", "role":fe["role"], "value":fe["value"], "value_status":value_status}],
                            node.created_at_step, anchor_value=fe["value"], value_status=value_status,
                            source_type="contrastable_anchor", test_mechanism="filled_value_contrast"))
        if config.get("direct_claim_targets"):
            for nid in self.initial_roots:
                if not any(c.source_node_id == nid for c in result):
                    node = self.nodes[nid]
                    result.append(Candidate(f"C{len(result)+1}", "direct_claim_anchor", node.text, nid, self.path(nid), 0,
                                            source_type="direct_claim_anchor", test_mechanism="claim_aspect_extraction"))
        for candidate in result:
            node = self.nodes[candidate.source_node_id]
            candidate.epistemic_status = node.epistemic_status
            candidate.modality = node.local_modality[:]
            candidate.local_modality = node.local_modality[:]
            candidate.inherited_scope = deepcopy(node.inherited_scope)
            candidate.source_origin = self.source_origin(node)
            if candidate.source_type in {"partial_slot", "unresolved_slot", "contrastable_anchor"}:
                candidate.source_origin.update(discovery_module="decomposition",
                    decomposition_call_id=self.decompositions.get(node.id,{}).get("call_id"),
                    slot_id=candidate.slot_id, fe_role=candidate.discovery_path[-1].get("role"))
            else:
                candidate.source_origin["discovery_module"] = "initialization" if candidate.source_type == "direct_claim_anchor" else "atomic_expansion" if candidate.source_type == "hypothetical_node" else "entity_reference" if candidate.source_type == "entity_reference" else "supplied_node"
            candidate.semantic_status = node.semantic_status
            candidate.claim_context_relations = self.claim_context_relations()
            candidate.provenance = [{"candidate_id":candidate.id,"source_node_id":candidate.source_node_id,"path":candidate.discovery_path,
                                     "source_type":candidate.source_type, "source_origin":candidate.source_origin,
                                     "local_modality":candidate.local_modality, "inherited_scope":candidate.inherited_scope,
                                     "value_status":candidate.value_status}]
            candidate.source_candidate_ids = [candidate.id]
            candidate.duplicate_exact = node.duplicate_exact[:]
        included = config.get("include_source_types")
        return result if included is None else [c for c in result if c.source_type in included]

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
        graph.nodes = {}
        for raw in data["nodes"]:
            n = deepcopy(raw)
            if "local_modality" not in n and (n.get("atomic_depth", 0) > 0 or str(n.get("creation_ref", "")).startswith("entity:")):
                combined = n.get("modality", [])
                n["local_modality"] = detect_modality(n["text"])
                n["inherited_scope"] = [{"source_node_id": "legacy_unknown", "legacy_combined_modality": combined,
                    "scope_extent": "legacy_combined_scope_unknown", "continuation_to_target": "uncertain",
                    "changes_target_local_semantics": False}]
            graph.nodes[n["id"]] = Node(**n)
        graph.edges = [Edge(**e) for e in data["edges"]]
        incoming = {e.target_id:e for e in graph.edges if e.edge_type in {"atomic","entity_reference"}}
        def restore_status(nid, seen=None):
            seen = set() if seen is None else seen
            if nid in seen:
                raise ValueError("Cycle in creation path")
            seen.add(nid)
            edge = incoming.get(nid)
            if edge:
                graph.nodes[nid].epistemic_status = "hypothetical" if edge.edge_type == "atomic" else restore_status(edge.source_id,seen)
            return graph.nodes[nid].epistemic_status
        for nid in graph.nodes:
            restore_status(nid)
        graph.slots = [Slot(**s) for s in data["slots"]]
        graph.decompositions = data["decompositions"]
        graph.initial_roots = data["initial_roots"]
        graph.discovery_order = [tuple(x) for x in data["discovery_order"]]
        return graph


def path_text(path):
    text = path[0]["text"]
    for part in path[1:]:
        if part["relation"] == "contrastable_anchor":
            text += f" --contrastable_anchor:{part['role']}--> {part['value']} (value_status: {part.get('value_status','unverified_value')})"
        elif part["relation"] == "core_fe_slot":
            text += f" --core_fe:{part['role']}--> {part['meaning']}"
            if part.get("value_hint"):
                text += f" (value hint: {part['value_hint']})"
        else:
            text += f" --{part['relation']}--> {part['text']}"
    return text
