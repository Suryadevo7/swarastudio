"""Test setup: isolated data dir, Huey in immediate mode, fake models."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="swara-test-")
os.environ["SWARA_DATA_DIR"] = _TMP
os.environ["SWARA_HUEY_IMMEDIATE"] = "1"
os.environ.setdefault("SWARA_FAKE_MODELS", "1")
os.environ.setdefault("SWARA_CREPE_MODEL", "tiny")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
# Reuse fonts already downloaded for the app (PDF tests), so tests don't need the network
_REPO_FONTS = Path(__file__).resolve().parents[2] / "data" / "models" / "fonts"
if _REPO_FONTS.is_dir():
    (Path(_TMP) / "models").mkdir(parents=True, exist_ok=True)
    (Path(_TMP) / "models" / "fonts").symlink_to(_REPO_FONTS, target_is_directory=True)

import numpy as np  # noqa: E402
import pytest  # noqa: E402
import soundfile as sf  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture(scope="session")
def client() -> TestClient:
    from app.main import app

    return TestClient(app)


@pytest.fixture
def wav_file(tmp_path: Path) -> Path:
    import make_test_audio as mta

    p = tmp_path / "toy song.wav"
    sf.write(p, mta.song_mix(seconds=4.0), mta.SR)
    return p


@pytest.fixture
def uploaded(client: TestClient, wav_file: Path) -> dict:
    with open(wav_file, "rb") as f:
        r = client.post("/api/songs", files={"file": (wav_file.name, f, "audio/wav")})
    assert r.status_code == 200, r.text
    return r.json()


def tone(freq: float, seconds: float = 2.0, sr: int = 44100) -> np.ndarray:
    t = np.arange(int(seconds * sr)) / sr
    return (0.5 * np.sin(2 * np.pi * freq * t)).astype(np.float32)


@pytest.fixture
def fresh_song(client: TestClient, tmp_path: Path) -> dict:
    """A newly uploaded unique song (no stems or analysis yet)."""
    import uuid

    import make_test_audio as mta

    y = mta.song_mix(seconds=2.0) + np.random.default_rng(uuid.uuid4().int % 2**32).normal(0, 1e-3, (88200, 2))
    p = tmp_path / "fresh.wav"
    sf.write(p, y.astype(np.float32), mta.SR)
    with open(p, "rb") as f:
        r = client.post("/api/songs", files={"file": ("fresh.wav", f, "audio/wav")})
    assert r.status_code == 200, r.text
    return r.json()
