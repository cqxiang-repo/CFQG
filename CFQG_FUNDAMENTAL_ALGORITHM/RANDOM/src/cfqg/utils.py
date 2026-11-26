import hashlib
import errno
import json
import re
import os
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from .schema import plain


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def digest(value):
    payload = json.dumps(plain(value), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def normalize(text):
    return re.sub(r"\s+", " ", text.replace("’", "'")).strip().casefold()


def has_span(text, mention):
    """Require a contiguous span, with word boundaries for Latin words."""
    text, mention = normalize(text), normalize(mention)
    if not mention:
        return False
    left = r"(?<![a-z0-9_])" if re.match(r"[a-z0-9_]", mention) else ""
    right = r"(?![a-z0-9_])" if re.search(r"[a-z0-9_]$", mention) else ""
    return re.search(left + re.escape(mention) + right, text) is not None


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


WINDOWS_IO_RETRY_DELAYS = (0.05, 0.1, 0.2, 0.4, 0.8, 1.0, 1.0, 1.0, 1.0)


def _retry_windows_io(operation):
    """Retry only local access/share/lock conflicts, never model requests."""
    for attempt in range(len(WINDOWS_IO_RETRY_DELAYS) + 1):
        try:
            return operation()
        except OSError as exc:
            native = getattr(exc, "winerror", None)
            # CPython's CRT-backed open() can expose only errno=EACCES/EPERM,
            # without winerror, even for transient Windows file sharing locks.
            transient = native in {5, 32, 33} or (
                os.name == "nt" and native is None and exc.errno in {errno.EACCES, errno.EPERM})
            if not transient or attempt == len(WINDOWS_IO_RETRY_DELAYS):
                raise
            time.sleep(WINDOWS_IO_RETRY_DELAYS[attempt])


def _atomic_text(path, text):
    path = Path(path)
    _retry_windows_io(lambda: path.parent.mkdir(parents=True, exist_ok=True))
    descriptor, name = _retry_windows_io(lambda: tempfile.mkstemp(
        prefix="." + path.name + ".", suffix=".tmp", dir=str(path.parent)))
    temp = Path(name)
    # Each write owns a different same-directory temp. On permanent failure,
    # retain its complete contents and preserve the original target for audit.
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(text)
        stream.flush()
        os.fsync(stream.fileno())
    _retry_windows_io(lambda: temp.replace(path))


def write_json(path, value):
    _atomic_text(path, json.dumps(plain(value), ensure_ascii=False, indent=2) + "\n")


def write_jsonl(path, records):
    _atomic_text(path, "".join(json.dumps(plain(record), ensure_ascii=False) + "\n" for record in records))


def append_jsonl(path, record):
    path = Path(path)
    _retry_windows_io(lambda: path.parent.mkdir(parents=True, exist_ok=True))
    line = json.dumps(plain(record), ensure_ascii=False) + "\n"
    # Only opening is retried: once writing starts, replaying a partial append
    # could duplicate or corrupt an event, so write/flush errors propagate.
    stream = _retry_windows_io(lambda: path.open("a", encoding="utf-8"))
    with stream:
        stream.write(line)
        stream.flush()


def safe_slug(value):
    return re.sub(r"[^a-zA-Z0-9_.-]", "_", str(value))[:80] or "claim"


def core_code_digest():
    root = Path(__file__).resolve().parents[2]
    paths = list((root / "src/cfqg").glob("*.py")) + list((root / "scripts").glob("*.py"))
    return digest({p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                   for p in sorted(paths)})
