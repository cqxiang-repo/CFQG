import copy
import tempfile
import unittest
from pathlib import Path

from cfqg.config import load_config
from cfqg.logging import TraceRecorder
from cfqg.prompts import PromptLibrary
from cfqg.registry import Registry

ROOT = Path(__file__).resolve().parents[1]


class Fixture(unittest.TestCase):
    def setUp(self):
        temp_parent = (ROOT / "runs" / "_test_tmp").resolve()
        temp_parent.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(prefix="cfqg_test_", dir=str(temp_parent))
        def cleanup():
            target = Path(self.temp.name).resolve()
            if not target.is_relative_to(temp_parent) or target == temp_parent:
                raise RuntimeError("Test cleanup target escaped the test workspace")
            self.temp.cleanup()
        self.addCleanup(cleanup)
        self.root = Path(self.temp.name)
        self.cfg = copy.deepcopy(load_config(ROOT / "config.legacy_v1.json"))
        self.cfg["feasibility"]["cache_path"] = str(self.root / "cache")
        self.cfg["api"]["api_key"] = "unit-test-secret-never-send"
        self.cfg["api"]["api_key_env"] = "CFQG_TEST_KEY_NOT_SET"
        self.cfg["api"]["base_url_env"] = "CFQG_TEST_URL_NOT_SET"
        self.cfg["model"] = dict.fromkeys(self.cfg["model"], "test-model")
        self.cfg["logging"]["console_progress"] = False
        self.claim = {"claim_id": "TEST_001", "claim": "I borrowed your car last week.", "hidden_story": "THIS_MUST_NOT_REACH_THE_MODEL"}
        self.registry = Registry(ROOT / self.cfg["registry_path"])
        self.prompts = PromptLibrary(ROOT / self.cfg["prompts_path"])

    def trace(self, name="trace", mock=True):
        return TraceRecorder(self.root / name, self.claim, self.cfg, 42, self.registry, self.prompts, mock)
