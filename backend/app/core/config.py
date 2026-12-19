"""Application settings, read once from environment variables (prefix SWARA_)."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]


def _env(name: str, default: str) -> str:
    return os.environ.get(f"SWARA_{name}", default)


@dataclass(frozen=True)
class Settings:
    """All tunable settings. Override any with an env var, e.g. SWARA_DATA_DIR=/mnt/music."""

    data_dir: Path = field(default_factory=lambda: Path(_env("DATA_DIR", str(REPO_ROOT / "data"))))
    device_pref: str = field(default_factory=lambda: _env("DEVICE", "auto"))
    model_2stem: str = field(default_factory=lambda: _env("MODEL_2STEM", "vocals_mel_band_roformer.ckpt"))
    model_2stem_fast: str = field(default_factory=lambda: _env("MODEL_2STEM_FAST", "UVR-MDX-NET-Voc_FT.onnx"))
    model_4stem: str = field(default_factory=lambda: _env("MODEL_4STEM", "htdemucs_ft.yaml"))
    basic_pitch_python: Path = field(
        default_factory=lambda: Path(
            _env("BASIC_PITCH_PYTHON", str(REPO_ROOT / ".venvs" / "basic-pitch" / "bin" / "python"))
        )
    )
    max_upload_mb: int = field(default_factory=lambda: int(_env("MAX_UPLOAD_MB", "300")))
    fake_models: bool = field(default_factory=lambda: _env("FAKE_MODELS", "0") == "1")

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def outputs_dir(self) -> Path:
        return self.data_dir / "outputs"

    @property
    def models_dir(self) -> Path:
        return self.data_dir / "models"

    @property
    def fonts_dir(self) -> Path:
        return self.data_dir / "models" / "fonts"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "swarastudio.db"

    @property
    def huey_path(self) -> Path:
        return self.data_dir / "huey.db"

    def ensure_dirs(self) -> None:
        for d in (self.uploads_dir, self.outputs_dir, self.models_dir, self.fonts_dir):
            d.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.ensure_dirs()
    return s


@lru_cache
def get_device() -> str:
    """Pick the compute device: SWARA_DEVICE override, else cuda → mps → cpu."""
    pref = get_settings().device_pref
    if pref != "auto":
        return pref
    try:
        import torch

        if torch.cuda.is_available():
            return "cuda"
        if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
            return "mps"
    except Exception:  # torch missing or broken: CPU still works for most features
        pass
    return "cpu"


def tool_status() -> dict[str, bool]:
    """Which external tools are available on PATH (or in the isolated venv)."""
    s = get_settings()
    try:
        import essentia  # noqa: F401

        has_essentia = True
    except Exception:
        has_essentia = False
    return {
        "ffmpeg": shutil.which("ffmpeg") is not None,
        "rubberband": shutil.which("rubberband") is not None,
        "musescore": any(shutil.which(n) for n in ("mscore", "musescore", "mscore4portable", "MuseScore4")),
        "basic_pitch": s.basic_pitch_python.exists(),
        "essentia": has_essentia,
    }
