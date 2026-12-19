"""Phase 6: every failure reaches the user as a plain, actionable message."""

from __future__ import annotations

import errno
import subprocess
import urllib.error

import pytest
from fastapi.testclient import TestClient

from app.core.errors import SwaraError, friendly


@pytest.mark.parametrize("exc,code", [
    (MemoryError(), "out_of_memory"),
    (RuntimeError("CUDA error: out of memory"), "out_of_memory"),
    (OSError(errno.ENOSPC, "No space left on device"), "disk_full"),
    (subprocess.TimeoutExpired(["ffmpeg"], 10), "took_too_long"),
    (FileNotFoundError(errno.ENOENT, "No such file or directory", "ffmpeg"), "tool_missing"),
    (FileNotFoundError(errno.ENOENT, "No such file or directory", "rubberband"), "tool_missing"),
    (PermissionError(errno.EACCES, "Permission denied", "/data/x"), "no_permission"),
    (urllib.error.URLError("Temporary failure in name resolution"), "download_failed"),
    (ConnectionError("Max retries exceeded with url"), "download_failed"),
    (RuntimeError("sqlite3.OperationalError: database is locked"), "busy"),
    (ValueError("weird"), "internal"),
])
def test_friendly_catalogue(exc: BaseException, code: str) -> None:
    err = friendly(exc)
    assert err.code == code
    assert err.message[0].isupper() and len(err.message) < 300
    assert "Traceback" not in err.message


def test_internal_errors_say_what_to_do() -> None:
    msg = friendly(ValueError("x" * 500)).message
    assert msg.startswith("Something went wrong") and "try again" in msg and len(msg) < 320


def test_swara_errors_pass_through() -> None:
    e = SwaraError("bad_params", "Nope.")
    assert friendly(e) is e


def test_api_errors_are_json_with_message(client: TestClient) -> None:
    r = client.get("/api/songs/doesnotexist")
    assert r.status_code == 404 and r.json()["error"] == "not_found" and "couldn't find" in r.json()["message"]
    r = client.post("/api/songs", files={"file": ("notes.txt", b"hello", "text/plain")})
    assert r.status_code == 415 and "MP3" in r.json()["message"]
