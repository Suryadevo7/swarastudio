"""Phase 0: storage/cache, job queue, upload/library API, friendly errors."""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.audio import io
from app.core import jobs, storage
from app.core.errors import SwaraError, friendly


def test_params_hash_is_order_independent() -> None:
    assert storage.params_hash({"a": 1, "b": 2}) == storage.params_hash({"b": 2, "a": 1})
    assert storage.params_hash({"a": 1}) != storage.params_hash({"a": 2})


def test_shifted_path_encodes_params() -> None:
    p = storage.shifted_path("abc", "instrumental", -2, 15)
    assert p.parts[-3:] == ("shifted", "instrumental", "-2_+15.wav")
    assert storage.shifted_path("abc", "mix", 0, 0, 0.8).name == "+0_+0_t0.80.wav"


def test_atomic_path_cleans_up_on_failure(tmp_path: Path) -> None:
    final = tmp_path / "out.txt"
    with pytest.raises(RuntimeError), storage.atomic_path(final) as tmp:
        tmp.write_text("half")
        raise RuntimeError("boom")
    assert not final.exists() and not list(tmp_path.glob(".tmp-*"))
    with storage.atomic_path(final) as tmp:
        tmp.write_text("whole")
    assert final.read_text() == "whole"


def test_compute_peaks_normalised() -> None:
    y = np.concatenate([np.zeros(1000), np.ones(1000) * 0.5])
    peaks = io.compute_peaks(y, n=10)
    assert len(peaks) == 10 and max(peaks) == 1.0 and peaks[0] == 0.0


def test_normalize_lufs_hits_target() -> None:
    from conftest import tone

    y = np.stack([tone(220, 5) * 0.1] * 2, axis=1)
    out = io.normalize_lufs(y, 44100, -14.0)
    assert abs(io.integrated_lufs(out, 44100) + 14.0) < 0.5
    assert np.abs(out).max() <= 0.971


def test_friendly_errors() -> None:
    assert friendly(MemoryError()).code == "out_of_memory"
    assert friendly(RuntimeError("CUDA error: out of memory")).code == "out_of_memory"
    e = SwaraError("x", "msg")
    assert friendly(e) is e


@jobs.handler("test_ok")
def _ok(ctx: jobs.JobContext) -> dict:
    ctx.progress(50, "half")
    return {"echo": ctx.params["x"]}


@jobs.handler("test_fail")
def _fail(ctx: jobs.JobContext) -> dict:
    raise MemoryError()


def test_job_lifecycle_success() -> None:
    job = jobs.create_job("test_ok", None, {"x": 7})
    assert job.status == "done" and job.progress == 100 and job.result == {"echo": 7}


def test_job_lifecycle_failure_is_friendly() -> None:
    job = jobs.create_job("test_fail", None, {})
    assert job.status == "failed" and job.error_code == "out_of_memory"
    assert "memory" in (job.error_message or "")


def test_unknown_job_kind() -> None:
    with pytest.raises(ValueError):
        jobs.create_job("nope", None, {})


def test_upload_list_delete(client: TestClient, uploaded: dict) -> None:
    assert uploaded["title"] == "toy song"
    assert 3.9 < uploaded["duration"] < 4.1
    sid = uploaded["id"]
    assert any(s["id"] == sid for s in client.get("/api/songs").json())
    peaks = client.get(f"/api/songs/{sid}/peaks").json()
    assert len(peaks) == 1600
    audio = client.get(f"/api/songs/{sid}/audio")
    assert audio.status_code == 200
    import io as _io

    import soundfile as sf

    data, sr = sf.read(_io.BytesIO(audio.content))
    assert sr == 44100 and data.shape[1] == 2
    r = client.get(f"/api/songs/{sid}/audio", headers={"Range": "bytes=0-99"})
    assert r.status_code == 206 and len(r.content) == 100
    assert client.patch(f"/api/songs/{sid}", json={"title": "New"}).json()["title"] == "New"
    assert client.delete(f"/api/songs/{sid}").json() == {"ok": True}
    assert client.get(f"/api/songs/{sid}").status_code == 404
    assert not storage.song_dir(sid).exists()


def test_upload_same_file_is_deduplicated(client: TestClient, wav_file: Path) -> None:
    ids = []
    for _ in range(2):
        with open(wav_file, "rb") as f:
            ids.append(client.post("/api/songs", files={"file": ("a.wav", f)}).json()["id"])
    assert ids[0] == ids[1]


def test_upload_rejects_unsupported(client: TestClient, tmp_path: Path) -> None:
    bad = tmp_path / "notes.txt"
    bad.write_text("hello")
    r = client.post("/api/songs", files={"file": ("notes.txt", bad.read_bytes())})
    assert r.status_code == 415 and r.json()["error"] == "unsupported_file"
    r = client.post("/api/songs", files={"file": ("fake.mp3", b"not really audio")})
    assert r.status_code == 415


def test_file_route_blocks_traversal(client: TestClient, uploaded: dict) -> None:
    r = client.get(f"/api/songs/{uploaded['id']}/files/../../swarastudio.db")
    assert r.status_code == 404


def test_system_and_models(client: TestClient) -> None:
    info = client.get("/api/system").json()
    assert info["device"] in ("cpu", "cuda", "mps") and "ffmpeg" in info["tools"]
    models = client.get("/api/models").json()
    assert {m["purpose"] for m in models} == {"2stem", "2stem_fast", "4stem"}


def test_job_sse_stream(client: TestClient) -> None:
    job = jobs.create_job("test_ok", None, {"x": time.time()})
    with client.stream("GET", f"/api/jobs/{job.id}/events") as r:
        body = "".join(r.iter_text())
    assert '"status":"done"' in body and "event: end" in body
