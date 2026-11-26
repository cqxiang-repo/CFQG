"""Audited analysis-only compatibility with the exact 6406ef6 runtime.

Search/semantic code and all ordinary config/asset checks remain mandatory.
Old manifests/state files are never rewritten to claim a new source digest.
"""
import hashlib
from pathlib import Path
from .utils import core_code_digest, digest

BASELINE_CORE = "ad35cc7bd09a63fff8d0a38a54165776c51ad18b04b146d7cf0d4efd1436eb7d"
ANALYSIS_REVISION = "technical_status_local_gain_v1"
OUTCOME_SCHEMA_REVISION = "local_observed_v1"
IO_PATCH_REVISION = "windows_atomic_io_retry_v2"
PRE_CRT_IO_CORE = "024490c48e30f651b78803bdd6ced19da96ad1a55ca1a7c192d785679868a05d"
PRE_BATCH_CORE = "908f01a3e2c34c099f46e15fbf49fa42f148610a9f083729bc89a797544106dd"
PRE_IO_CORE = "706401c97295995dbc9e15788ee9e4375b89e1fbe7488c2b0ffa0516f6d1feec"
SEMANTIC_FILES = {"cli.py": "f9e4d72833c1b983ef255d183d31a22c8d39345111a755198b19e1fbaaa69d36", 'policies.py': '7497bdd87c384438d3032c4a5edd373760984a901a14e212851ff60ecb4ec570', 'search.py': 'e5421b3f5268bc3f2aa86d58cd8d78dc974a806cad710f63fbf8e8fd778f0282', 'initialize.py': 'e0ffabfbef71554d231a2a3f6517996ce8bb855e2e4fa3499f329eb179da0166', 'decompose.py': '221d2e130698d75f28a4bc893d07fc2fb895651958856839795545bc92b86412', 'admission.py': 'eac0303c0f61bd87e63be00538a835a9a92d656e66d46e4bd4d01e113bc476ef', 'registry.py': 'bb1de24e044bb6b02332a42681a776c38e1bbc0933d040c7e4611673c86ee37b', 'graph_store.py': '38a1e6534edb21346f6cfe3d60b132b5d4e030c65828a2a2c5bb72937be11a9b', 'schema.py': '721a220e7579b04f566dd8d673d56a4bb8e539a2bdad17fbbea9398a9850fdee', 'parsers.py': 'c92615b64e47f08e9a3e75aa1acad086d64f297a4fb3d1f082150227effe5e12', 'llm_client.py': 'd6c9b8cf30c20227afa8203dcfce90a5e9b02d4b9f6d427f18ddeafba7a29251', 'config.py': '770b711c9b76812533f6d547f046b98f3a55313d676448c8a0c5147bf184926f', 'feasibility.py': '3f5016ef4b8b193ed2f46d4dd989b52a76f21c12f1764ae9b92580c79b3f5df9', 'families.py': 'f0e3955215a429447edc6112b0127805042420b1ec8fa07ed34cdfdaacdacc2d', 'generate.py': 'd5dbfa0d70b4e69f9ecb91b77b87e84fe058a3cef8679dc8d85aecf27ad90b15', 'candidate_pool.py': 'ef750ed357a3f0230c479079ecf82b7825dd923aab3698753f050fcbf2723f4d', 'source_metrics.py': '7a4c131e0dddb04fc589f7b1d98a3bdb0c300842f80e04f4cada5278c1670e41', 'costs.py': '7795dc2eff62444668e134cfd43e3880d0a80e54e613e09934510fd15867b66f', 'utils.py': 'cefebe5c0de9ceba1add6a7d022ccf8f001f95180cec2259b2f0cd31a47e421f', 'logging.py': 'abcbeeae4dbec345630b61c77b4867700c5198959db3db7462dab3f409722aec', 'claim_splits.py': 'f2de2377e7d1c40db4fa90ed1de5442223591b8ee2199f3acd9f9dfde072d67f'}


def compatible_core(recorded):
    current = core_code_digest()
    if recorded == current:
        return True
    if recorded not in {BASELINE_CORE, PRE_IO_CORE, PRE_CRT_IO_CORE, PRE_BATCH_CORE}:
        return False
    folder = Path(__file__).resolve().parent
    return all(hashlib.sha256((folder / name).read_bytes()).hexdigest() == sha
               for name, sha in SEMANTIC_FILES.items())


def shared_contracts_match(recorded, current):
    if recorded == current:
        return True
    return (compatible_core(recorded.get("core_code_digest"))
            and {k:v for k,v in recorded.items() if k != "core_code_digest"}
            == {k:v for k,v in current.items() if k != "core_code_digest"})


def analysis_experiment_contract(manifest):
    params = manifest.get("experiment_parameters")
    recorded = manifest["experiment_contract"]
    if params is not None and digest(params) != recorded:
        raise ValueError("Experiment parameter fingerprint mismatch")
    if params and params.get("core_code_digest") != core_code_digest() and compatible_core(params.get("core_code_digest")):
        return digest({**params, "core_code_digest":core_code_digest()})
    return recorded


def compatibility_reason(recorded):
    if recorded in {PRE_IO_CORE, PRE_CRT_IO_CORE, PRE_BATCH_CORE}:
        return "audited Windows I/O and batch failure reporting upgrade; search, model requests, prompts and existing shared states unchanged"
    return "audited 6406ef6 status/analysis and local I/O upgrade; original attempts and shared states preserved"
