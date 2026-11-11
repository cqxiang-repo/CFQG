import random

from cfqg.admission import hard_admission
from cfqg.allocate import allocate_k
from cfqg.entities import initial_mentions, recover_roles, register_mentions
from cfqg.graph_store import GraphStore
from cfqg.schema import ChallengeFamily, CoreFE
from cfqg.utils import has_span

from _support import Fixture


class GraphRegistryTests(Fixture):
    def test_exact_registry_and_role_subkind_filters(self):
        graph = GraphStore()
        actor = graph.add_node(text="B helped A.", kind="situation", roles={"x": "B", "others": ["A"]})
        unknown = graph.add_node(text="A was helped.", kind="situation")
        entity = graph.add_node(text="B's car", kind="entity", entity_subkind="artifact")
        deep = graph.add_node(text="brakes", kind="entity", atomic_depth=2)
        actions = self.registry.legal_actions(graph, set(), 2)
        self.assertEqual(len(self.registry.by_name), 23)
        self.assertIn((actor.id, "oReact"), actions)
        self.assertNotIn((unknown.id, "xReact"), actions)
        self.assertIn((entity.id, "ObjectUse"), actions)
        self.assertNotIn((entity.id, "Desires"), actions)
        self.assertFalse(any(a[0] == deep.id or a[1] == "isFilledBy" for a in actions))
        self.assertEqual(actions, sorted(actions))
        self.assertNotIn((actor.id, "oReact"), self.registry.legal_actions(graph, {(actor.id, "oReact")}, 2))

    def test_entity_depth_and_creation_path_and_independent_identity(self):
        graph, trace = GraphStore(), self.trace()
        root = graph.add_node(text="A and B went camping.", kind="situation")
        graph.initial_roots.append(root.id)
        event = graph.add_node(text="A and B set up a tent.", kind="situation", atomic_depth=1, created_at_step=1)
        graph.add_edge(root.id, event.id, "HasSubEvent", "atomic", 1)
        register_mentions(graph, event, ["a tent", "a tent", "A", "invented lamp"], 1, trace)
        tent = graph.nodes["N3"]
        self.assertEqual(tent.atomic_depth, 1)
        part = graph.add_node(text="tent poles", kind="entity", atomic_depth=2, created_at_step=2)
        graph.add_edge(tent.id, part.id, "MadeUpOf", "atomic", 2)
        self.assertEqual([p["relation"] for p in graph.path(part.id)], [None, "HasSubEvent", "entity_reference", "MadeUpOf"])
        another = graph.add_node(text="A used a tent.", kind="situation", atomic_depth=1)
        register_mentions(graph, another, ["a tent"], 3, trace)
        self.assertEqual(sum(n.text == "a tent" for n in graph.nodes.values()), 2)

    def test_only_partial_and_unresolved_form_slots(self):
        graph = GraphStore()
        node = graph.add_node(text="A borrowed B's car.", kind="situation")
        graph.initial_roots = [node.id]
        graph.add_slots(node, [CoreFE("actor", "filled", "A", "Actor."), CoreFE("item", "partial", "B's car", "Item."), CoreFE("purpose", "unresolved", None, "Purpose.")], 0)
        self.assertEqual(len(graph.slots), 2)
        candidates = graph.candidates(self.cfg["candidates"])
        self.assertEqual([c.candidate_kind for c in candidates], ["slot", "slot"])
        self.assertEqual(GraphStore.from_snapshot(graph.snapshot()).snapshot(), graph.snapshot())

    def test_initial_car_extraction_requires_text_span(self):
        self.assertIn("B's car", initial_mentions("A borrowed B's car last week."))
        self.assertFalse(has_span("carpet", "car"))

    def test_new_roles_are_not_inherited_or_taken_from_passives(self):
        self.assertEqual(recover_roles("B helped A revise a paper."), {"x": "B", "others": ["A"]})
        self.assertEqual(recover_roles("A was helped by B."), {"x": "none", "others": []})
        self.assertEqual(recover_roles("A inspected B's car."), {"x": "A", "others": []})
        self.assertEqual(recover_roles("B's car was inspected by A."), {"x": "none", "others": []})

    def test_admission_ignores_unanchored_mention_but_rejects_self_copy(self):
        graph = GraphStore()
        node = graph.add_node(text="A borrowed B's car.", kind="situation")
        action = (node.id, "HasSubEvent")
        parsed = {"text": "A unlocked B's car.", "kind": "situation", "entity_mentions": ["B's car", "an airplane"]}
        result = hard_admission(action, parsed, graph, self.registry, 2)
        self.assertTrue(result["accepted"])
        self.assertEqual(result["sanitized_entity_mentions"], ["B's car"])
        parsed["text"] = node.text
        self.assertFalse(hard_admission(action, parsed, graph, self.registry, 2)["accepted"])

    def test_allocation_uses_unused_members_before_variants(self):
        graph = GraphStore()
        for i in range(3):
            graph.add_node(text=f"object {i}", kind="entity")
        candidates = graph.candidates(self.cfg["candidates"])
        families = [ChallengeFamily("F1", "exp", "relation", "item", "pattern", ["C1", "C2"]), ChallengeFamily("F2", "exp", "other", "item", "pattern", ["C3"])]
        tasks = allocate_k(families, candidates, 5, random.Random(42))
        self.assertEqual(len(tasks), 5)
        self.assertEqual({t["family_id"] for t in tasks[:2]}, {"F1", "F2"})
        self.assertEqual({t["candidate_id"] for t in tasks[:3]}, {"C1", "C2", "C3"})
        self.assertTrue(all(t["variant_index"] > 1 for t in tasks[3:]))
        self.assertEqual(allocate_k([], candidates, 3, random.Random(0)), [])
