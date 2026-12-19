"""Audio decode/encode (ffmpeg), read/write (soundfile), peaks and loudness helpers."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

from app.core.errors import SwaraError, unsupported_file

SUPPORTED_EXTS = {".mp3", ".wav", ".m4a", ".flac", ".ogg", ".aac", ".mp4", ".opus", ".wma"}
UPLOAD_EXTS = {".mp3", ".wav", ".m4a", ".flac", ".ogg"}
SR = 44100


def probe_duration(path: Path) -> float:
    """Return duration in seconds using ffprobe; raise unsupported_file if it has no audio."""
    cmd = [
        "ffprobe", "-v", "error", "-select_streams", "a:0",
        "-show_entries", "stream=codec_type:format=duration", "-of", "json", str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise unsupported_file(path.name)
    info = json.loads(proc.stdout or "{}")
    if not info.get("streams"):
        raise unsupported_file(path.name)
    try:
        return float(info["format"]["duration"])
    except (KeyError, ValueError):
        raise unsupported_file(path.name) from None


def decode_to_wav(src: Path, dst: Path, sr: int = SR, channels: int = 2) -> None:
    """Decode any supported file to 16-bit PCM WAV at `sr` Hz with `channels` channels."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-v", "error", "-i", str(src), "-vn", "-ac", str(channels), "-ar", str(sr),
        "-c:a", "pcm_s16le", "-f", "wav", str(dst),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise unsupported_file(src.name)


def encode(src_wav: Path, dst: Path, fmt: str, title: str | None = None) -> None:
    """Encode a WAV to mp3 (320k), m4a (AAC 256k) or wav (copy)."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    codec = {
        "mp3": ["-c:a", "libmp3lame", "-b:a", "320k"],
        "m4a": ["-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart"],
        "wav": ["-c:a", "pcm_s16le"],
    }.get(fmt)
    if codec is None:
        raise SwaraError("bad_format", f"Unknown export format {fmt}.")
    meta = ["-metadata", f"title={title}"] if title else []
    container = {"mp3": "mp3", "m4a": "ipod", "wav": "wav"}[fmt]
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(src_wav), *codec, *meta, "-f", container, str(dst)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise SwaraError("encode_failed", f"Could not create the {fmt.upper()} file: {proc.stderr[-300:]}")


def read_audio(path: Path, mono: bool = False) -> tuple[np.ndarray, int]:
    """Read audio as float32. Returns (samples, sr); shape (n,) if mono else (n, channels)."""
    y, sr = sf.read(str(path), dtype="float32", always_2d=True)
    if mono:
        return y.mean(axis=1), sr
    return y, sr


def write_wav(path: Path, y: np.ndarray, sr: int, subtype: str = "PCM_16") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(path), np.clip(y, -1.0, 1.0), sr, subtype=subtype, format="WAV")


def compute_peaks(y: np.ndarray, n: int = 1600) -> list[float]:
    """Max-abs envelope with `n` buckets, normalised to 0..1 (for instant waveform display)."""
    mono = np.abs(y if y.ndim == 1 else y.max(axis=1))
    if len(mono) == 0:
        return [0.0] * n
    edges = np.linspace(0, len(mono), n + 1).astype(int)
    peaks = np.array([mono[a:b].max() if b > a else 0.0 for a, b in zip(edges[:-1], edges[1:], strict=True)])
    top = peaks.max() or 1.0
    return [round(float(p / top), 4) for p in peaks]


def integrated_lufs(y: np.ndarray, sr: int) -> float:
    import pyloudnorm as pyln

    return float(pyln.Meter(sr).integrated_loudness(y))


def normalize_lufs(y: np.ndarray, sr: int, target: float = -14.0, ceiling: float = 0.97) -> np.ndarray:
    """Gain to `target` LUFS, then soft-limit peaks above `ceiling` (keeps loudness within ~0.5 LU)."""
    current = integrated_lufs(y, sr)
    if not np.isfinite(current):
        return y
    out = y * (10 ** ((target - current) / 20.0))
    return soft_limit(out, ceiling)


def soft_limit(y: np.ndarray, ceiling: float = 0.97) -> np.ndarray:
    """Pass samples below 80% of the ceiling unchanged; smoothly compress the rest under the ceiling."""
    knee = 0.8 * ceiling
    a = np.abs(y)
    over = a > knee
    if not over.any():
        return y
    out = y.copy()
    span = ceiling - knee
    out[over] = np.sign(y[over]) * (knee + span * np.tanh((a[over] - knee) / span))
    return out
