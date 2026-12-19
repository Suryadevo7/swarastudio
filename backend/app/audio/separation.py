"""Stem separation with audio-separator (RoFormer / MDX-Net / Demucs).

The song is processed in overlapping chunks (crossfaded) so we can report real progress and keep
memory bounded on long songs. Output stems are written as 16-bit WAV at 44.1 kHz:
  2-stem modes -> vocals.wav, instrumental.wav
  4-stem mode  -> vocals.wav, drums.wav, bass.wav, other.wav (+ instrumental.wav = drums+bass+other)
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from functools import partial
from pathlib import Path
from typing import Any

import numpy as np
from scipy.signal import butter, sosfiltfilt

from app.audio import io
from app.audio.models import is_downloaded
from app.core.config import get_device, get_settings
from app.core.errors import SwaraError, model_missing
from app.core.jobs import JobContext, handler
from app.core.storage import atomic_path, source_wav, stems_dir

log = logging.getLogger(__name__)

MODES = ("2stem", "2stem_fast", "4stem")
STEMS = {"2stem": ["vocals", "instrumental"], "2stem_fast": ["vocals", "instrumental"],
         "4stem": ["vocals", "drums", "bass", "other", "instrumental"]}

Progress = Callable[[float, str], None]


def model_for(mode: str) -> str:
    s = get_settings()
    if mode not in MODES:
        raise SwaraError("bad_mode", f"Unknown separation mode {mode}.")
    return {"2stem": s.model_2stem, "2stem_fast": s.model_2stem_fast, "4stem": s.model_4stem}[mode]


def canonical_stem(name: str, mode: str) -> str:
    """Map a model's stem label (e.g. 'Vocals', 'No Vocals', 'Other') to our stem names."""
    n = name.lower().replace("_", " ")
    if "no vocal" in n or "instrument" in n or "karaoke" in n:
        return "instrumental"
    if "vocal" in n:
        return "vocals"
    for k in ("drums", "bass", "guitar", "piano"):
        if k in n:
            return k
    return "instrumental" if mode != "4stem" else "other"


def chunk_bounds(n: int, sr: int, chunk_s: float = 30.0, overlap_s: float = 2.0) -> list[tuple[int, int]]:
    """Split n samples into equal-sized [start, end) chunks of at most chunk_s seconds, overlapping by overlap_s."""
    size, ov = int(chunk_s * sr), int(overlap_s * sr)
    if n <= size:
        return [(0, n)]
    k = int(np.ceil((n - ov) / (size - ov)))
    length = int(np.ceil((n + (k - 1) * ov) / k))
    step = length - ov
    return [(i * step, min(n, i * step + length)) if i < k - 1 else (i * step, n) for i in range(k)]


def overlap_add(chunks: list[tuple[int, np.ndarray]], n: int, overlap: int) -> np.ndarray:
    """Join chunk outputs (start, audio) with linear crossfades over the overlapping region."""
    ch = chunks[0][1].shape[1]
    out = np.zeros((n, ch), dtype=np.float32)
    weight = np.zeros((n, 1), dtype=np.float32)
    for i, (start, y) in enumerate(chunks):
        m = len(y)
        w = np.ones((m, 1), dtype=np.float32)
        if i > 0 and overlap > 0:
            k = min(overlap, m)
            w[:k, 0] = np.linspace(0, 1, k)
        if i < len(chunks) - 1 and overlap > 0:
            k = min(overlap, m)
            w[-k:, 0] = np.minimum(w[-k:, 0], np.linspace(1, 0, k))
        out[start:start + m] += y[:m] * w
        weight[start:start + m] += w
    return out / np.maximum(weight, 1e-6)


# ---- model runners ---------------------------------------------------------------------------

_sep_lock = threading.Lock()
_loaded: dict[str, Any] = {}


def _separator(model: str) -> Any:
    """Load (once per worker process) an audio-separator Separator for `model`."""
    from audio_separator.separator import Separator

    if model in _loaded:
        return _loaded[model]
    _loaded.clear()  # keep one model in memory at a time
    s = get_settings()
    sep = Separator(
        model_file_dir=str(s.models_dir), output_dir=str(s.models_dir / "_tmp"), log_level=logging.WARNING,
        normalization_threshold=1.0,  # only scales down if a chunk would clip, so gain stays consistent
        use_autocast=get_device() == "cuda", sample_rate=io.SR,
    )
    sep.load_model(model)
    _loaded[model] = sep
    return sep


def _estimate(progress: Progress, lo: float, hi: float, t0: float, expected: float, msg: str) -> None:
    """Report time-based progress inside one chunk (capped at 95% of the chunk's span)."""
    progress(lo + (hi - lo) * min(0.95, (time.monotonic() - t0) / expected), msg)


@contextmanager
def _ticker(fn: Callable[[], None], every: float = 1.0) -> Iterator[None]:
    """Call fn() every `every` seconds in a background thread while the block runs."""
    stop = threading.Event()

    def loop() -> None:
        while not stop.wait(every):
            fn()

    th = threading.Thread(target=loop, daemon=True)
    th.start()
    try:
        yield
    finally:
        stop.set()
        th.join()


def run_model(model: str, mode: str, y: np.ndarray, sr: int, progress: Progress) -> dict[str, np.ndarray]:
    """Separate stereo audio `y` (n, 2) with the real model, chunk by chunk."""
    with _sep_lock:
        progress(1, "Loading the sound model…")
        sep = _separator(model)
        bounds = chunk_bounds(len(y), sr)
        overlap = int(2.0 * sr)
        parts: dict[str, list[tuple[int, np.ndarray]]] = {}
        per_second: float | None = None  # measured processing seconds per audio second
        for i, (a, b) in enumerate(bounds):
            lo, hi = 5 + 90 * i / len(bounds), 5 + 90 * (i + 1) / len(bounds)
            msg = f"Separating… part {i + 1} of {len(bounds)}"
            expected = (b - a) / sr * (per_second or {"cuda": 0.2, "mps": 0.8}.get(get_device(), 2.8))
            progress(lo, msg)
            t0 = time.monotonic()
            with _ticker(partial(_estimate, progress, lo, hi, t0, expected, msg)):
                out = sep.separate_numpy(y[a:b], sr)
            per_second = (time.monotonic() - t0) / ((b - a) / sr)
            for label, audio in out.items():
                stem = canonical_stem(label, mode)
                arr = np.asarray(audio, dtype=np.float32)
                if arr.ndim == 1:
                    arr = np.stack([arr, arr], axis=1)
                arr = arr[: b - a]
                if len(arr) < b - a:
                    arr = np.pad(arr, ((0, b - a - len(arr)), (0, 0)))
                parts.setdefault(stem, []).append((a, arr))
        return {k: overlap_add(v, len(y), overlap) for k, v in parts.items()}


def fake_model(mode: str, y: np.ndarray, sr: int, progress: Progress) -> dict[str, np.ndarray]:
    """Fast stand-in for tests/demo (SWARA_FAKE_MODELS=1): centre band-pass = 'vocals'."""
    progress(10, "Separating (test mode)…")
    mid = y.mean(axis=1)
    sos = butter(4, [250, 5000], btype="band", fs=sr, output="sos")
    vocals_m = sosfiltfilt(sos, mid).astype(np.float32)
    vocals = np.stack([vocals_m, vocals_m], axis=1)
    inst = (y - vocals).astype(np.float32)
    if mode != "4stem":
        return {"vocals": vocals, "instrumental": inst}
    low = sosfiltfilt(butter(4, 150, btype="low", fs=sr, output="sos"), inst, axis=0).astype(np.float32)
    high = sosfiltfilt(butter(4, 6000, btype="high", fs=sr, output="sos"), inst, axis=0).astype(np.float32)
    return {"vocals": vocals, "bass": low, "drums": high, "other": (inst - low - high).astype(np.float32)}


def separate(song_id: str, mode: str, progress: Progress) -> dict[str, Path]:
    """Separate a song's source.wav into stems (cached). Returns {stem: path}."""
    model = model_for(mode)
    out_dir = stems_dir(song_id, model)
    wanted = STEMS[mode]
    if all((out_dir / f"{s}.wav").exists() for s in wanted):
        progress(100, "Already separated")
        return {s: out_dir / f"{s}.wav" for s in wanted}
    if not is_downloaded(model):
        raise model_missing(model)
    y, sr = io.read_audio(source_wav(song_id))
    runner = fake_model if get_settings().fake_models else run_model
    if runner is run_model:
        stems = run_model(model, mode, y, sr, progress)
    else:
        stems = fake_model(mode, y, sr, progress)
    if mode == "4stem":
        stems["instrumental"] = sum(stems[k] for k in ("drums", "bass", "other") if k in stems)  # type: ignore[assignment]
    elif "instrumental" not in stems:
        stems["instrumental"] = y - stems["vocals"]
    progress(96, "Saving stems…")
    for name in wanted:
        with atomic_path(out_dir / f"{name}.wav") as tmp:
            io.write_wav(tmp, stems[name], sr)
    return {s: out_dir / f"{s}.wav" for s in wanted}


def list_separations(song_id: str) -> dict[str, dict[str, Any]]:
    """Which separations exist for a song: {mode: {model, stems: {name: relative path}}}."""
    found: dict[str, dict[str, Any]] = {}
    for mode in MODES:
        model = model_for(mode)
        d = stems_dir(song_id, model)
        if all((d / f"{s}.wav").exists() for s in STEMS[mode]):
            found[mode] = {"model": model,
                           "stems": {s: f"stems/{d.name}/{s}.wav" for s in STEMS[mode]}}
    return found


@handler("separate")
def separate_job(ctx: JobContext) -> dict[str, Any]:
    assert ctx.song_id
    mode = ctx.params.get("mode", "2stem")
    separate(ctx.song_id, mode, ctx.progress)
    return {"mode": mode, **list_separations(ctx.song_id)[mode]}
