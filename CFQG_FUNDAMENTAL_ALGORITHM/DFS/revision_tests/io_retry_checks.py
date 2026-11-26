"""Offline checks for bounded Windows file locking; no request is retried."""
import ctypes
import errno
import json
import os
from pathlib import Path
import threading
from unittest.mock import patch

from cfqg.utils import WINDOWS_IO_RETRY_DELAYS, append_jsonl, write_json


def denied(code=32):
    error = PermissionError(errno.EACCES, "synthetic local file lock")
    error.winerror = code
    return error


def check_io_retries(case):
    folder = case.work / "io_retries"
    folder.mkdir()
    target = folder / "state.json"
    target.write_text('{"old": true}', encoding="utf-8")
    original_replace = Path.replace
    count = 0
    def transient(path, destination):
        nonlocal count
        count += 1
        if count <= 2:
            raise denied(32 if count == 1 else 5)
        return original_replace(path, destination)
    with patch.object(Path, "replace", transient), patch("cfqg.utils.time.sleep") as sleep:
        write_json(target, {"new": True})
    case.assertEqual(count, 3)
    case.assertEqual(sleep.call_count, 2)
    case.assertEqual(json.loads(target.read_text(encoding="utf-8")), {"new": True})
    case.assertFalse(list(folder.glob(".state.json.*.tmp")))

    permanent = folder / "permanent.json"
    permanent.write_text('{"original": true}', encoding="utf-8")
    with patch.object(Path, "replace", side_effect=denied(5)) as replace, patch("cfqg.utils.time.sleep") as sleep:
        with case.assertRaises(PermissionError):
            write_json(permanent, {"pending": True})
    case.assertEqual(replace.call_count, len(WINDOWS_IO_RETRY_DELAYS) + 1)
    case.assertEqual(sleep.call_count, len(WINDOWS_IO_RETRY_DELAYS))
    case.assertEqual(json.loads(permanent.read_text(encoding="utf-8")), {"original": True})
    pending = list(folder.glob(".permanent.json.*.tmp"))
    case.assertEqual(len(pending), 1)
    case.assertEqual(json.loads(pending[0].read_text(encoding="utf-8")), {"pending": True})

    events = folder / "events.jsonl"
    original_open = Path.open
    openings = 0
    def locked_open(path, *args, **kwargs):
        nonlocal openings
        if path == events and args and args[0] == "a":
            openings += 1
            if openings <= 2:
                raise denied()
        return original_open(path, *args, **kwargs)
    with patch.object(Path, "open", locked_open), patch("cfqg.utils.time.sleep"):
        append_jsonl(events, {"event": "one"})
    case.assertEqual(openings, 3)
    case.assertEqual([json.loads(line) for line in events.read_text(encoding="utf-8").splitlines()], [{"event": "one"}])

    if os.name == "nt":
        crt_target = folder / "crt.json"
        crt_count = 0
        def crt_locked(path, destination):
            nonlocal crt_count
            crt_count += 1
            if crt_count <= 2:
                raise PermissionError(errno.EACCES, "synthetic CRT file lock")
            return original_replace(path, destination)
        with patch.object(Path, "replace", crt_locked), patch("cfqg.utils.time.sleep"):
            write_json(crt_target, {"crt_retry": True})
        case.assertEqual(crt_count, 3)
        case.assertEqual(json.loads(crt_target.read_text(encoding="utf-8")), {"crt_retry": True})
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                      wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        kernel.CreateFileW.restype = wintypes.HANDLE
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel.CreateFileW(str(target), 0x80000000, 0x1 | 0x2, None, 3, 0x80, None)
        case.assertNotEqual(handle, ctypes.c_void_p(-1).value)
        closed = threading.Event()
        def release():
            if not closed.is_set():
                kernel.CloseHandle(handle)
                closed.set()
        timer = threading.Timer(0.25, release)
        timer.daemon = True
        timer.start()
        try:
            write_json(target, {"native_lock_recovered": True})
        finally:
            timer.join(1)
            release()
        case.assertEqual(json.loads(target.read_text(encoding="utf-8")), {"native_lock_recovered": True})
