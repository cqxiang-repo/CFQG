"""Download a pinned official DialFact release; no datasets are committed to Git."""
import argparse
import hashlib
import json
import urllib.request
from pathlib import Path

from llm import atomic_json

REVISION = "386831c2c6dc01375a082fb08d159a3b04a8e073"
FILES = {"valid_split.jsonl": "data/valid_split.jsonl", "test_split.jsonl": "data/test_split.jsonl",
         "LICENSE.txt": "LICENSE.txt", "README.md": "README.md"}


def fetch(output, revision=REVISION):
    if len(revision) != 40 or any(c not in "0123456789abcdef" for c in revision):
        raise ValueError("Use a full, pinned upstream commit SHA")
    output.mkdir(parents=True, exist_ok=True)
    previous = output / "dataset_manifest.json"
    old = json.loads(previous.read_text(encoding="utf-8")) if previous.exists() else None
    if old and old["revision"] != revision:
        raise ValueError("This directory contains a different release; use another --output-dir")
    files = []
    for name, remote in FILES.items():
        url = f"https://raw.githubusercontent.com/salesforce/DialFact/{revision}/{remote}"
        # Fetch even when an unmanifested file already exists: establish its true version.
        if not old or not (output / name).exists():
            with urllib.request.urlopen(url, timeout=45) as response:
                data = response.read()
            temp = output / (name + ".tmp")
            temp.write_bytes(data)
            temp.replace(output / name)
        data = (output / name).read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        if old and sha != next(x["sha256"] for x in old["files"] if x["file"] == name):
            raise ValueError(f"Downloaded file changed: {name}")
        files.append({"file": name, "sha256": sha, "bytes": len(data), "url": url})
    manifest = {"repository": "https://github.com/salesforce/DialFact", "revision": revision,
                "files": files, "license_file": "LICENSE.txt", "license": "BSD-3-Clause (upstream repository)",
                "publication": "https://aclanthology.org/2022.acl-long.263/",
                "redistribution": "Dataset files remain local; preserve upstream license/attribution if redistributing."}
    atomic_json(previous, manifest)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path(__file__).resolve().parents[1] / "../datasets/dialfact")
    parser.add_argument("--revision", default=REVISION)
    args = parser.parse_args()
    result = fetch(args.output_dir.resolve(), args.revision)
    print(json.dumps(result, ensure_ascii=False, indent=2))
