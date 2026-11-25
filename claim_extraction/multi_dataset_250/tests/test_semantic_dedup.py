import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from llm import atomic_json
from pipeline import write_jsonl
from semantic_dedup import (embed, finalize, find_pairs, load_pool, make_pair,
                            read_decisions, save_snapshot, select_claims)


def row(uid, text, dataset="rocstories"):
    return {"claim_id": uid, "claim": text, "dataset": dataset, "source_group_id": uid,
            "construction": {"verification_basis_type": "shared_history"}, "metadata": {}}


class SelectionTests(unittest.TestCase):
    def test_similarity_only_recalls_and_never_automatically_deletes(self):
        rows = [row("a", "I gave you a book."), row("b", "You gave me a book.")]
        pairs = find_pairs(rows, [[1, 0], [1, 0]], 0.85)
        self.assertEqual(len(pairs), 1)
        selected, removed, pending, _, summary = select_claims(rows, pairs, {}, 2)
        self.assertEqual(len(selected["rocstories"]), 2)
        self.assertFalse(removed)
        self.assertEqual(len(pending), 1)
        self.assertEqual(summary["status"], "review_required")
        decisions = {pairs[0]["pair_id"]: {"decision": "DISTINCT"}}
        self.assertEqual(select_claims(rows, pairs, decisions, 2)[-1]["status"], "complete")

    def test_paraphrases_removed_then_reserve_replenishes_quota(self):
        rows = [row("a", "I helped you fix your computer."), row("b", "I helped you repair your computer."),
                row("c", "We went hiking last summer.")]
        pair = make_pair(rows[0], rows[1], 0.95)
        decisions = {pair["pair_id"]: {"decision": "DUPLICATE"}}
        selected, removed, _, _, summary = select_claims(rows, [pair], decisions, 2)
        self.assertEqual([r["claim_id"] for r in selected["rocstories"]], ["a", "c"])
        self.assertEqual(removed[0]["removed_id"], "b")
        self.assertEqual(summary["status"], "complete")

    def test_chain_is_not_a_connected_component_merge(self):
        rows = [row("a", "Claim A"), row("b", "Claim B"), row("c", "Claim C")]
        ab, bc = make_pair(rows[0], rows[1], .95), make_pair(rows[1], rows[2], .95)
        decisions = {p["pair_id"]: {"decision": "DUPLICATE"} for p in [ab, bc]}
        selected, removed, _, _, _ = select_claims(rows, [ab, bc], decisions, 2)
        self.assertEqual([r["claim_id"] for r in selected["rocstories"]], ["a", "c"])
        self.assertEqual(len(removed), 1)

    def test_direction_modality_negation_and_constraints_survive_distinct_review(self):
        for first, second in [("I gave you a book.", "You gave me a book."),
                              ("I bought you a book.", "I wanted to buy you a book."),
                              ("I called you.", "I did not call you."),
                              ("We hiked last summer.", "We hiked last winter.")]:
            with self.subTest(second=second):
                rows = [row("a", first), row("b", second)]
                pair = make_pair(*rows, .99)
                decisions = {pair["pair_id"]: {"decision": "DISTINCT"}}
                result = select_claims(rows, [pair], decisions, 2)
                self.assertEqual(len(result[0]["rocstories"]), 2)
                self.assertEqual(result[-1]["status"], "complete")

    def test_cross_dataset_translation_is_report_only(self):
        rows = [row("a", "I helped you fix your computer."), row("b", "我帮你修过电脑。", "teleantifraud")]
        pair = make_pair(*rows, .99)
        decisions = {pair["pair_id"]: {"decision": "DUPLICATE"}}
        selected, removed, _, cross, summary = select_claims(rows, [pair], decisions, 1)
        self.assertEqual([len(v) for v in selected.values()], [1, 1])
        self.assertFalse(removed)
        self.assertEqual(cross[0]["decision"], "DUPLICATE")
        self.assertEqual(summary["status"], "complete")

    def test_literal_dedup_and_shortfall_remain_explicit(self):
        rows = [row("a", "We went hiking!"), row("b", "we went hiking.")]
        result = select_claims(rows, [], {}, 2)
        self.assertEqual(result[1][0]["reason"], "normalized_literal")
        self.assertEqual(result[-1]["status"], "insufficient_sources")
        self.assertEqual(result[-1]["shortfall"]["rocstories"], 1)

    def test_bad_vectors_rejected_and_cosine_normalizes(self):
        rows = [row("a", "A"), row("b", "B")]
        self.assertEqual(len(find_pairs(rows, [[10, 0], [2, 0]], .9)), 1)
        for vectors in ([[0, 0], [1, 0]], [[1, float("nan")], [1, 0]], [[1], [1, 0]]):
            with self.assertRaises(ValueError):
                find_pairs(rows, vectors, .85)


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.rows = [row("a", "I helped you fix your computer."), row("b", "I helped you repair your computer."),
                     row("c", "We went hiking.")]
        self.pair = make_pair(self.rows[0], self.rows[1], .95)
        self.snapshot = save_snapshot(self.root, self.rows, [self.pair],
                                      {"model": "test embedding", "resolved_revision": "test-sha"}, .85)

    def test_pending_partial_then_reviewed_complete_without_overwriting_originals(self):
        original = self.root / "rocstories/claims.full.jsonl"
        write_jsonl(original, self.rows[:2])
        before = original.read_bytes()
        pending = finalize(self.snapshot, target=2)
        self.assertEqual(pending["status"], "review_required")
        self.assertTrue(pending["active_combined_file"].endswith(".partial.jsonl"))
        write_jsonl(self.snapshot / "semantic_decisions.jsonl", [
            {"pair_id": self.pair["pair_id"], "decision": "DUPLICATE", "reason": "same commitment"}])
        complete = finalize(self.snapshot, target=2)
        self.assertEqual(complete["status"], "complete")
        self.assertNotEqual(pending["output_dir"], complete["output_dir"])
        self.assertTrue(Path(pending["output_dir"]).exists())
        rows = [json.loads(x) for x in (Path(complete["output_dir"]) / complete["active_combined_file"]).read_text(encoding="utf-8").splitlines()]
        self.assertEqual([r["claim_id"] for r in rows], ["a", "c"])
        self.assertTrue(all(set(r) == {"claim_id", "claim"} for r in rows))
        self.assertEqual(before, original.read_bytes())
        self.assertEqual(complete["threshold"], .85)

    def test_stale_conflicting_and_unreviewed_decisions_rejected(self):
        path = self.snapshot / "semantic_decisions.jsonl"
        for records in ([{"pair_id": "stale", "decision": "DUPLICATE"}],
                        [{"pair_id": self.pair["pair_id"], "decision": "UNREVIEWED"}],
                        [{"pair_id": self.pair["pair_id"], "decision": "DUPLICATE"},
                         {"pair_id": self.pair["pair_id"], "decision": "DISTINCT"}]):
            write_jsonl(path, records)
            with self.assertRaises(ValueError):
                read_decisions(path, [self.pair])

    def test_tampered_snapshot_and_changed_snapshot_destination_rejected(self):
        write_jsonl(self.snapshot / "pool.jsonl", self.rows[:1])
        with self.assertRaisesRegex(ValueError, "Snapshot"):
            finalize(self.snapshot, target=1)
        with self.assertRaisesRegex(ValueError, "Different semantic snapshot"):
            save_snapshot(self.root, self.rows[:1], [], {"model": "test"}, .8, self.snapshot)

    def test_recover_reserve_from_calls_in_original_sampling_order(self):
        directory = self.root / "rocstories"
        sources = [{"source_unit_id": r["claim_id"], "source_dataset": "ROCStories", "source_group_id": r["claim_id"],
                    "source_key": r["claim_id"], "source_files": ["story.txt"], "metadata": {}} for r in self.rows]
        write_jsonl(directory / "sources.jsonl", sources)
        # One exported row, but all three were audited KEEP.
        write_jsonl(directory / "claims.full.jsonl", self.rows[:1])
        atomic_json(directory / "calls/000001.json", {"status": "success", "stage": "constructor",
            "records": [{"id": r["claim_id"], "claim": r["claim"], "eligible": True} for r in reversed(self.rows)]})
        atomic_json(directory / "calls/000002.json", {"status": "success", "stage": "auditor",
            "records": [{"id": r["claim_id"], "decision": "KEEP"} for r in self.rows]})
        pool = load_pool(self.root, ["rocstories"])
        self.assertEqual([r["claim_id"] for r in pool], ["a", "b", "c"])

    def test_optional_encoder_parameters_and_revision_are_recorded(self):
        class Vectors(list):
            shape = (3, 2)

        class FakeModel:
            max_seq_length = 512

            def encode(self, texts, **kwargs):
                self.kwargs = kwargs
                return Vectors([[1, 0], [1, 0], [0, 1]])

            def _first_module(self):
                return types.SimpleNamespace(auto_model=types.SimpleNamespace(config=types.SimpleNamespace(_commit_hash="resolved-sha")))

        model = FakeModel()
        constructor = unittest.mock.Mock(return_value=model)
        fake_module = types.SimpleNamespace(SentenceTransformer=constructor)
        with patch.dict(sys.modules, {"sentence_transformers": fake_module}), patch("semantic_dedup.version", return_value="test-version"):
            vectors, metadata = embed(self.rows, "BAAI/bge-m3", "pinned", True, "cpu", 16)
        self.assertEqual(metadata["resolved_revision"], "resolved-sha")
        self.assertEqual(metadata["requested_revision"], "pinned")
        constructor.assert_called_once_with("BAAI/bge-m3", revision="pinned", device="cpu", local_files_only=True)
        self.assertTrue(model.kwargs["normalize_embeddings"])


if __name__ == "__main__":
    unittest.main()
