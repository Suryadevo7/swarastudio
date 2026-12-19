"""Pitch shift and time-stretch with Rubber Band.

Engine chain: rubberband CLI (R3 "fine" engine, optional formant preservation, pitch + tempo in ONE
pass) → pedalboard (bundles the Rubber Band library) → librosa (lower quality, flagged to the user).
"""

from __future__ import annotations

import logging
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

log = logging.getLogger(__name__)

ENGINES = ("rubberband", "pedalboard", "librosa")


def available_engines() -> list[str]:
    out = []
    if shutil.which("rubberband"):
        out.append("rubberband")
    try:
        import pedalboard  # noqa: F401

        out.append("pedalboard")
    except ImportError:
        pass
    out.append("librosa")
    return out


def _rubberband(y: np.ndarray, sr: int, semitones: float, tempo: float, formant: bool) -> np.ndarray:
    with tempfile.TemporaryDirectory() as d:
        src, dst = Path(d) / "in.wav", Path(d) / "out.wav"
        sf.write(src, y, sr, subtype="FLOAT")
        cmd = ["rubberband", "-q", "--fine", "-p", f"{semitones:.4f}", "-T", f"{tempo:.6f}"]
        if formant:
            cmd.append("--formant")
        cmd += [str(src), str(dst)]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr[-300:])
        out, _ = sf.read(dst, dtype="float32", always_2d=y.ndim == 2)
        return out


def _pedalboard(y: np.ndarray, sr: int, semitones: float, tempo: float, formant: bool) -> np.ndarray:
    import pedalboard

    x = (y.T if y.ndim == 2 else y[None, :]).astype(np.float32)
    out = pedalboard.time_stretch(x, float(sr), stretch_factor=float(tempo), pitch_shift_in_semitones=float(semitones),
                                  high_quality=True, preserve_formants=formant)
    return out.T if y.ndim == 2 else out[0]


def _librosa(y: np.ndarray, sr: int, semitones: float, tempo: float, formant: bool) -> np.ndarray:
    import librosa

    def one(ch: np.ndarray) -> np.ndarray:
        if abs(tempo - 1.0) > 1e-6:
            ch = librosa.effects.time_stretch(ch, rate=tempo)
        if abs(semitones) > 1e-6:
            ch = librosa.effects.pitch_shift(ch, sr=sr, n_steps=semitones)
        return ch

    if y.ndim == 1:
        return one(y)
    return np.stack([one(y[:, c]) for c in range(y.shape[1])], axis=1)


def shift(y: np.ndarray, sr: int, semitones: float = 0.0, tempo: float = 1.0, formant: bool = False,
          engine: str | None = None) -> tuple[np.ndarray, str]:
    """Shift pitch by `semitones` (fractional OK) and change speed by `tempo` (1.2 = 20% faster).

    Returns (audio, engine used). Length changes by 1/tempo; pitch change keeps the length.
    """
    if abs(semitones) < 1e-6 and abs(tempo - 1.0) < 1e-6:
        return y, "none"
    order = [engine] if engine else available_engines()
    funcs = {"rubberband": _rubberband, "pedalboard": _pedalboard, "librosa": _librosa}
    last: Exception | None = None
    for name in order:
        try:
            return funcs[name](y, sr, semitones, tempo, formant).astype(np.float32), name
        except Exception as exc:  # fall through to the next engine
            log.warning("pitch engine %s failed: %s", name, exc)
            last = exc
    raise RuntimeError(f"All pitch-shift engines failed: {last}")
