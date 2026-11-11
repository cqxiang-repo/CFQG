import unittest

from cfqg.mock import mock_response
from cfqg.parsers import ParseError, normalize_candidate_tags, parse_challenge, parse_decomposition, parse_expansion, parse_families, parse_feasibility, parse_initialization


class ParserTests(unittest.TestCase):
    def test_initial_actor_direction_and_modal_text_preserved(self):
        raw = "[NODE 1]\npredicate: attempt_visit\ntext: B tried to visit A.\nkind: situation\nx: B\no: A\n[/NODE]"
        nodes, relations = parse_initialization(raw)
        self.assertEqual(nodes[0]["roles"], {"x": "B", "others": ["A"]})
        self.assertEqual(nodes[0]["text"], "B tried to visit A.")
        self.assertEqual(relations, [])

    def test_initial_multiroot_explicit_relations(self):
        raw = mock_response("initialization", "", "1")
        raw += "\n" + raw.replace("NODE 1", "NODE 2") + "\n[RELATIONS]\n1 | before | 2\n[/RELATIONS]"
        self.assertEqual(parse_initialization(raw)[1], [(1, "before", 2)])
        with self.assertRaises(ParseError):
            parse_initialization(raw.replace("before | 2", "before | 3"))

    def test_no_extra_fields_fences_or_multiple_expansions(self):
        raw = mock_response("expansion", "ATOMIC Relation:\nMadeUpOf", "1")
        for bad in [raw + "\ncomment", "```text\n" + raw + "\n```", raw + "\n" + raw,
                    raw.replace("kind: entity", "kind: idea"), raw.replace("entity_mentions: none", "entity_mentions: none\nscore: 1")]:
            with self.subTest(bad=bad), self.assertRaises(ParseError):
                parse_expansion(bad)

    def test_decomposition_status_and_duplicate_roles(self):
        raw = "[FRAME]\nname: borrowing\n[/FRAME]\n[CORE_FE]\nitem | partial | B's car | Borrowed item.\nplace | unresolved | none | A core place.\n[/CORE_FE]"
        _, elements = parse_decomposition(raw)
        self.assertIsNone(elements[1].value)
        for bad in [raw.replace("unresolved | none", "filled | none"), raw.replace("place |", "item |"), raw.replace("none |", "a place |")]:
            with self.subTest(bad=bad), self.assertRaises(ParseError):
                parse_decomposition(bad)
        self.assertEqual(parse_decomposition("[FRAME]\nname: unknown_frame\n[/FRAME]\n[CORE_FE]\nNONE\n[/CORE_FE]")[1], [])

    def test_feasibility_all_three_yes_is_computed(self):
        raw = mock_response("feasibility", "[C1]\n[C2]", "1")
        results = parse_feasibility(raw.replace("accessibility: yes", "accessibility: no", 1), ["C1", "C2"])
        self.assertFalse(results[0].valid)
        self.assertTrue(results[1].valid)
        for bad in [raw.replace("relevance: yes", "relevance: true"), raw.replace("reason:", "decision:"), raw.replace("[C2]", "[C1]")]:
            with self.subTest(bad=bad), self.assertRaises(ParseError):
                parse_feasibility(bad, ["C1", "C2"])

    def test_family_exact_partition_not_subset(self):
        raw = mock_response("family", "[C1]\n[C2]", "1")
        family = parse_families(raw, ["C1", "C2"])[0]
        self.assertEqual(family.members, ["C1", "C2"])
        for member_text in ["C1", "C1,C1", "C1,C2,C3"]:
            with self.subTest(member_text=member_text), self.assertRaises(ParseError):
                parse_families(raw.replace("C1,C2", member_text), ["C1", "C2"])

    def test_valid_family_groups_are_canonically_ordered_without_regrouping(self):
        raw = mock_response("family", "[C2]", "1")
        raw += "\n" + mock_response("family", "[C1]\n[C3]", "1").replace("GROUP 1", "GROUP 2")
        changes = []
        families = parse_families(raw, ["C1", "C2", "C3"], changes)
        self.assertEqual([(f.id, f.members) for f in families], [("F1", ["C1", "C3"]), ("F2", ["C2"])])
        self.assertEqual(changes[0]["mapping"][0]["source_group"], "F2")
        self.assertEqual(changes[0]["mapping"][0]["canonical_family"], "F1")

    def test_family_sorting_does_not_allow_missing_or_duplicate_members(self):
        raw = mock_response("family", "[C2]", "1")
        raw += "\n" + mock_response("family", "[C2]", "1").replace("GROUP 1", "GROUP 2")
        with self.assertRaises(ParseError):
            parse_families(raw, ["C1", "C2"])

    def test_feasibility_literal_template_brackets_are_losslessly_normalized(self):
        raw = mock_response("feasibility", "[C1]\n[C10]", "1")
        malformed = raw.replace("[/C1]", "[/<C1>]").replace("[/C10]", "[/<C10>]")
        fixed, changes = normalize_candidate_tags(malformed)
        self.assertEqual(fixed, raw)
        self.assertEqual(len(changes), 2)
        self.assertEqual(parse_feasibility(malformed, ["C1", "C10"]), parse_feasibility(raw, ["C1", "C10"]))

    def test_tag_compatibility_still_rejects_missing_wrong_and_duplicate_ids(self):
        raw = mock_response("feasibility", "[C1]\n[C2]", "1")
        malformed = raw.replace("[/C1]", "[/<C1>]").replace("[/C2]", "[/<C2>]")
        for bad in [malformed.replace("[/<C2>]", "[/<C3>]"), malformed.replace("[C2]", "[C1]").replace("[/<C2>]", "[/<C1>]"), malformed.split("[C2]")[0]]:
            with self.subTest(bad=bad), self.assertRaises(ParseError):
                parse_feasibility(bad, ["C1", "C2"])

    def test_generation_rejects_templates_and_missing_fields(self):
        raw = mock_response("generation", "", "1")
        self.assertTrue(parse_challenge(raw)["question"])
        with self.assertRaises(ParseError):
            parse_challenge(raw.replace("question:", "explanation:"))
        with self.assertRaises(ParseError):
            parse_challenge(raw.replace("测试标记是红色", "测试标记是{color}"))
