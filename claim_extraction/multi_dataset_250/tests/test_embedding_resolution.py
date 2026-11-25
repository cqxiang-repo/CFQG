import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from embedding import LocalEncoder, resolve_model_reference


class RevisionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.sha = "a" * 40
        self.settings = {"embedding_model": "BAAI/bge-m3", "embedding_revision": None,
                         "local_files_only": False, "device": "cpu", "embedding_batch_size": 32}
        self.cache = Mock(return_value=None)
        self.api = Mock()
        self.api.return_value.model_info.return_value = types.SimpleNamespace(sha=self.sha)
        self.hub = patch.dict(sys.modules, {"huggingface_hub": types.SimpleNamespace(
            HfApi=self.api, try_to_load_from_cache=self.cache)})
        self.hub.start()
        self.addCleanup(self.hub.stop)

    def snapshot(self):
        directory = self.root / "snapshots" / self.sha
        directory.mkdir(parents=True)
        (directory / "config.json").write_text("{}", encoding="utf-8")
        (directory / "pytorch_model.bin").write_bytes(b"test weights")
        self.cache.return_value = str(directory / "config.json")
        return directory

    def test_complete_cache_loads_local_without_hub_or_second_weights_fetch(self):
        directory = self.snapshot()
        reference, revision, local, origin = resolve_model_reference(self.settings)
        self.assertEqual((reference, revision, local, origin), (str(directory), self.sha, True, "hf_cache_snapshot"))
        self.api.assert_not_called()

    def test_online_resolution_pins_before_loading(self):
        reference, revision, local, origin = resolve_model_reference(self.settings)
        self.assertEqual((reference, revision, local, origin), ("BAAI/bge-m3", self.sha, False, "hub_pinned_revision"))
        self.api.return_value.model_info.assert_called_once_with("BAAI/bge-m3", revision="main")

    def test_explicit_commit_needs_no_metadata_lookup(self):
        self.settings["embedding_revision"] = self.sha
        self.assertEqual(resolve_model_reference(self.settings)[1], self.sha)
        self.api.assert_not_called()

    def test_offline_missing_cache_fails_before_loading(self):
        self.settings["local_files_only"] = True
        with self.assertRaisesRegex(RuntimeError, "No cached embedding commit"):
            resolve_model_reference(self.settings)
        self.api.assert_not_called()

    def test_mismatched_pinned_cache_is_rejected(self):
        self.snapshot()
        self.settings["embedding_revision"] = "b" * 40
        with self.assertRaisesRegex(RuntimeError, "does not match"):
            resolve_model_reference(self.settings)

    def test_encoder_works_without_private_config_commit_attribute(self):
        directory = self.snapshot()
        model = types.SimpleNamespace(max_seq_length=8192, get_sentence_embedding_dimension=lambda: 1024)
        constructor = Mock(return_value=model)
        with patch.dict(sys.modules, {"sentence_transformers": types.SimpleNamespace(SentenceTransformer=constructor)}), patch("embedding.version", return_value="test-version"):
            encoder = LocalEncoder(self.settings)
        self.assertEqual(encoder.metadata["resolved_revision"], self.sha)
        constructor.assert_called_once_with(str(directory), revision=None, device="cpu", local_files_only=True)

    def test_local_model_still_uses_file_fingerprint(self):
        directory = self.root / "local-model"
        directory.mkdir()
        (directory / "weights.bin").write_bytes(b"weights")
        self.settings["embedding_model"] = str(directory)
        model = types.SimpleNamespace(max_seq_length=512, get_sentence_embedding_dimension=lambda: 3)
        with patch.dict(sys.modules, {"sentence_transformers": types.SimpleNamespace(SentenceTransformer=Mock(return_value=model))}), patch("embedding.version", return_value="test-version"):
            encoder = LocalEncoder(self.settings)
        self.assertIsNone(encoder.metadata["resolved_revision"])
        self.assertTrue(encoder.metadata["local_model_fingerprint"])
        self.api.assert_not_called()

    def test_modern_dimension_api_needs_no_deprecated_method(self):
        self.snapshot()
        model = types.SimpleNamespace(max_seq_length=8192, get_embedding_dimension=lambda: 1024)
        constructor = Mock(return_value=model)
        with patch.dict(sys.modules, {"sentence_transformers": types.SimpleNamespace(SentenceTransformer=constructor)}), patch("embedding.version", return_value="test-version"):
            encoder = LocalEncoder(self.settings)
        self.assertEqual(encoder.metadata["dimensions"], 1024)
