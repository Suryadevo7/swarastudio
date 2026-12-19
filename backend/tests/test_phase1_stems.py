"""Phase 1: stem separation (models mocked)."""

from __future__ import annotations

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.audio import separation as S


def test_chunk_bounds_cover_and_overlap() -> None:
    sr = 1000
    b = S.chunk_bounds(95_000, sr, chunk_s=30, overlap_s=2)
    assert b[0][0] == 0 and b[-1][1] == 95_000
    for (_a0, a1), (b0, _) in zip(b, b[1:], strict=False):
        assert a1 - b0 == 2000  # exact overlap
    sizes = [e - s for s, e in b]
    assert max(sizes) <= 30_000 and max(sizes) - min(sizes) <= len(b)
    assert S.chunk_bounds(500, sr) == [(0, 500)]


def test_overlap_add_reconstructs_signal() -> None:
    sr = 100
    y = np.random.default_rng(0).normal(size=(10_000, 2)).astype(np.float32)
    bounds = S.chunk_bounds(len(y), sr, chunk_s=30, overlap_s=2)
    joined = S.overlap_add([(a, y[a:b]) for a, b in bounds], len(y), 2 * sr)
    assert np.allclose(joined, y, atol=1e-5)


@pytest.mark.parametrize(
    ("label", "mode", "want"),
    [("Vocals", "2stem", "vocals"), ("Other", "2stem", "instrumental"), ("No Vocals", "2stem", "instrumental"),
     ("Instrumental", "2stem_fast", "instrumental"), ("Drums", "4stem", "drums"), ("Other", "4stem", "other")],
)
def test_canonical_stem(label: str, mode: str, want: str) -> None:
    assert S.canonical_stem(label, mode) == want


def test_run_model_with_mocked_separator(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeSep:
        def separate_numpy(self, audio: np.ndarray, sr: int) -> dict[str, np.ndarray]:
            return {"Vocals": audio * 0.25, "Other": audio * 0.75}

    monkeypatch.setattr(S, "_separator", lambda model: FakeSep())
    sr = 1000
    y = np.random.default_rng(1).normal(size=(75_000, 2)).astype(np.float32)
    calls: list[float] = []
    out = S.run_model("m", "2stem", y, sr, lambda p, m="": calls.append(p))
    assert set(out) == {"vocals", "instrumental"}
    assert np.allclose(out["vocals"], y * 0.25, atol=1e-5) and np.allclose(out["instrumental"], y * 0.75, atol=1e-5)
    assert len(calls) >= 3


def test_separate_job_and_cache(client: TestClient, uploaded: dict) -> None:
    sid = uploaded["id"]
    info = client.get(f"/api/songs/{sid}/stems").json()
    assert info["separations"] == {} and info["estimates"]["2stem"] > 0
    job = client.post(f"/api/songs/{sid}/separate", json={"mode": "2stem"}).json()
    assert job["status"] == "done", job
    stems = job["result"]["stems"]
    assert set(stems) == {"vocals", "instrumental"}
    r = client.get(f"/api/songs/{sid}/files/{stems['vocals']}")
    assert r.status_code == 200 and r.headers["content-type"].startswith("audio/")
    # cache hit: second request completes immediately with "Already separated"
    again = client.post(f"/api/songs/{sid}/separate", json={"mode": "2stem"}).json()
    assert again["status"] == "done"
    assert "2stem" in client.get(f"/api/songs/{sid}/stems").json()["separations"]


def test_four_stem_has_instrumental_sum(client: TestClient, uploaded: dict) -> None:
    sid = uploaded["id"]
    job = client.post(f"/api/songs/{sid}/separate", json={"mode": "4stem"}).json()
    assert set(job["result"]["stems"]) == {"vocals", "drums", "bass", "other", "instrumental"}


def test_bad_mode_is_rejected(client: TestClient, uploaded: dict) -> None:
    r = client.post(f"/api/songs/{uploaded['id']}/separate", json={"mode": "9stem"})
    assert r.status_code == 400 and r.json()["error"] == "bad_mode"


@pytest.mark.slow
def test_real_fast_separation_on_toy_song() -> None:
    """Real MDX-Net model: the voice (centre, harmonic) should dominate the vocals stem."""
    import soundfile as sf

    from app.core.config import REPO_ROOT

    y, sr = sf.read(REPO_ROOT / "data/test_audio/toy_song.wav", dtype="float32")
    out = S.run_model(S.model_for("2stem_fast"), "2stem_fast", y, sr, lambda p, m="": None)
    assert out["vocals"].shape == y.shape
    assert np.sqrt((out["vocals"] ** 2).mean()) > 0.02
