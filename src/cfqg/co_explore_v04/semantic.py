"""Small graph and admission against the existing per-node ATOMIC Registry."""
from dataclasses import asdict, dataclass
import re
from types import SimpleNamespace

from .schema import NodeDraft


NODE_KINDS = {"situation", "state"}
FOCAL_TAIL = {"xAttr", "xReact", "xWant", "xIntent", "oReact", "oWant"}
EARLIER = {"isAfter", "xNeed", "xReason"}
LATER = {"isBefore", "Causes", "xEffect", "oEffect"}


def numeric_values(text):
    return set(re.findall(r"\d+(?:[.,]\d+)*", text))


def text_key(text):
    words = re.findall(r"\w+", text)
    return " ".join("A" if word == "A" else word.casefold() for word in words
                    if word == "A" or word.casefold() not in {"a", "the", "possibly", "perhaps"})


@dataclass(frozen=True)
class Node:
    id: str
    text: str
    kind: str
    x: str | None
    others: tuple[str, ...]
    depth: int
    origin: str
    epistemic_status: str
    step: int


class Graph:
    def __init__(self, registry, max_depth):
        self.registry, self.max_depth = registry, max_depth
        self.nodes, self.edges, self.slots = {}, {}, {}
        self._texts, self._parents, self._slot_keys = set(), {}, set()

    def add_node(self, draft, *, step, origin, head=None, relation=None, subject=None):
        node = Node(
            id=f"N{len(self.nodes)}", text=draft.text, kind=draft.kind, x=draft.x,
            others=tuple(draft.others),
            depth=0 if origin != "expansion" else head.depth + 1, origin=origin,
            epistemic_status={"claim": "claim_asserted", "contextual_view": "interpretation",
                              "expansion": "hypothetical"}[origin], step=step,
        )
        self.nodes[node.id] = node
        self._texts.add(text_key(node.text))
        if head:
            edge = dict(id=f"E{len(self.edges) + 1}", head=head.id, tail=node.id, relation=relation, step=step)
            if subject:
                edge["subject"] = subject
            self.edges[edge["id"]] = edge
            self._parents[node.id] = edge
        return node

    def eligibility(self, node, name):
        relation = self.registry.by_name.get(name)
        if relation is None:
            return "unknown_relation"
        if relation["output_mode"] != "proposition":
            return "filler_only"
        if node.depth >= self.max_depth:
            return "max_depth"
        if node.kind not in relation["input_kinds"]:
            return "head_kind"
        if not self.registry.eligible(
            SimpleNamespace(kind=node.kind, atomic_depth=node.depth, entity_subkind=None,
                            roles={"x": node.x or "unknown", "others": node.others}), relation, self.max_depth
        ):
            return "head_roles_or_scope"
        if not NODE_KINDS.intersection(self.registry.target_kinds(name)):
            return "tail_kind"
        return None

    def legal_relations(self, node_id):
        return [name for name in sorted(self.registry.by_name) if self.eligibility(self.nodes[node_id], name) is None]

    def subject(self, node, relation):
        requires = self.registry.by_name[relation]["requires"]
        if "other" in requires:
            return node.others[0]
        return node.x if "x" in requires else None

    def admit(self, raw, head, relation, step, claim):
        draft = NodeDraft.model_validate(raw)
        if numeric_values(draft.text) - numeric_values(claim + "\n" + head.text):
            raise ValueError("new numeric value is unsupported by Claim or Head")
        if draft.kind not in self.registry.target_kinds(relation):
            raise ValueError("unsupported tail kind for relation")
        key = text_key(draft.text)
        if not key or key == text_key(head.text):
            raise ValueError("self-copy")
        if key in self._texts:
            raise ValueError("duplicate candidate")
        subject = self.subject(head, relation)
        if subject and relation != "xNeed" and subject not in draft.roles:
            raise ValueError("relation subject is missing from Tail")
        if subject and relation in FOCAL_TAIL and draft.x != subject:
            raise ValueError("Tail focus disagrees with the relation subject")
        # Screen explicit head-relative markers only; general semantic entailment is not decidable here.
        prefix = draft.text.lstrip().casefold()
        if ((relation in EARLIER and re.match(r"^(?:afterward|after the (?:head|current) (?:event|situation))\b", prefix))
                or (relation in LATER and re.match(r"^(?:beforehand|before the (?:head|current) (?:event|situation))\b", prefix))):
            raise ValueError("explicit temporal marker reverses the relation")
        if relation == "Causes" and re.match(r"^(?:as part of\b|one (?:step|component) (?:of|is)\b|a subevent\b)", prefix):
            raise ValueError("Causes requires a consequence, not a constituent")
        return self.add_node(draft, step=step, origin="expansion", head=head, relation=relation, subject=subject)

    def add_slot(self, node, slot):
        key = node.id, slot["frame"], slot["fe"]
        if key not in self._slot_keys:
            self._slot_keys.add(key)
            slot_id = f"S{len(self.slots) + 1}"
            self.slots[slot_id] = dict(slot, id=slot_id, node_id=node.id, step=node.step)
            return slot_id
        return None

    def local_context(self, node_id):
        """Two nearest parent steps with full text, in root-to-leaf order."""
        context = []
        while node_id in self._parents and len(context) < 2:
            edge = self._parents[node_id]
            parent = self.nodes[edge["head"]]
            context.append(f"{parent.id}: {parent.text} → {edge['relation']} → {node_id}")
            node_id = parent.id
        return "\n".join(reversed(context))

    def new_items(self, since_step):
        return {key: [item for item in items if item["step"] > since_step]
                for key, items in self.export().items() if key in {"nodes", "edges", "slots"}}

    def export(self):
        return dict(root_id="N0" if self.nodes else None, nodes=[asdict(n) for n in self.nodes.values()],
                    edges=list(self.edges.values()), slots=list(self.slots.values()))
