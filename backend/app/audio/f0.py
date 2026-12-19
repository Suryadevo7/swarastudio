"""Monophonic pitch (f0) tracking: torchcrepe (full model, 10 ms hop, periodicity voicing), pyin fallback."""

from __future__ import annotations

import logging
import os
import sys
import types
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from scipy.signal import medfilt

from app.core.config import get_device

log = logging.getLogger(__name__)

HOP_S = 0.01
FMIN, FMAX = 50.0, 1100.0


@dataclass
class F0Track:
    times: np.ndarray  # seconds
    f0: np.ndarray  # Hz, NaN where unvoiced
    periodicity: np.ndarray  # 0..1 voicing confidence
    method: str
    energy: np.ndarray | None = None  # RMS loudness per frame (for re-attack / dip detection)

    def to_npz(self) -> dict[str, np.ndarray]:
        d = {"times": self.times, "f0": self.f0, "periodicity": self.periodicity, "method": np.array(self.method)}
        if self.energy is not None:
            d["energy"] = self.energy
        return d

    @classmethod
    def from_npz(cls, d: dict) -> F0Track:
        return cls(d["times"], d["f0"], d["periodicity"], str(d["method"]), d.get("energy"))


def frame_energy(y: np.ndarray, sr: int, n_frames: int) -> np.ndarray:
    """RMS loudness at the 10 ms f0 hop (centred 20 ms windows), length n_frames."""
    hop = int(round(sr * HOP_S))
    win = 2 * hop
    pad = np.pad(y.astype(np.float64), (win // 2, win))
    sq = np.concatenate([[0.0], np.cumsum(pad ** 2)])
    starts = np.arange(n_frames) * hop
    ends = np.minimum(starts + win, len(pad))
    return np.sqrt((sq[ends] - sq[starts]) / win)


def _import_torchcrepe() -> types.ModuleType:
    # torchcrepe imports torchaudio only for torchcrepe.load.audio(), which we never use; torchaudio is
    # excluded from the env because it doesn't load with current torch. See CLAUDE.md.
    sys.modules.setdefault("torchaudio", types.ModuleType("torchaudio"))
    import torchcrepe

    return torchcrepe


def crepe_f0(y: np.ndarray, sr: int, model: str | None = None, voicing_threshold: float = 0.5,
             progress: Callable[[float, str], None] | None = None, chunk_s: float = 60.0) -> F0Track:
    """torchcrepe f0 at 10 ms hop; frames with periodicity < threshold become NaN; median filtered.

    Processed in `chunk_s` pieces so long songs report progress (frames are independent; only the
    Viterbi smoothing restarts at a chunk edge, which is harmless at 60 s).
    """
    import librosa
    import torch

    tc = _import_torchcrepe()
    model = model or default_crepe_model()
    x = librosa.resample(y.astype(np.float32), orig_sr=sr, target_sr=16000) if sr != 16000 else y.astype(np.float32)
    device = get_device()
    device = device if device in ("cuda", "mps") else "cpu"
    step = int(chunk_s * 16000)
    fs, ps = [], []
    n_chunks = max(1, int(np.ceil(len(x) / step)))
    for i in range(n_chunks):
        if progress:
            progress(100.0 * i / n_chunks, f"Following the melody… {int(100 * i / n_chunks)}%")
        seg = x[i * step:(i + 1) * step]
        n_frames = int(np.ceil(len(seg) / 160))
        if len(seg) < 1024:
            fs.append(np.full(n_frames, np.nan))
            ps.append(np.zeros(n_frames))
            continue
        # torchcrepe dithers bin → Hz with numpy's global RNG; seed it locally so results are reproducible
        rng_state = np.random.get_state()
        np.random.seed(i)
        try:
            f0, per = tc.predict(torch.tensor(seg)[None], 16000, hop_length=160, fmin=FMIN, fmax=FMAX, model=model,
                                 decoder=tc.decode.viterbi, return_periodicity=True, batch_size=1024, device=device,
                                 pad=True)
        finally:
            np.random.set_state(rng_state)
        per = tc.filter.median(per, 3)
        fs.append(f0[0].cpu().numpy().astype(np.float64)[:n_frames])
        ps.append(per[0].cpu().numpy().astype(np.float64)[:n_frames])
    f = medfilt(np.concatenate(fs), 5)
    p = np.concatenate(ps)
    f[p < voicing_threshold] = np.nan
    times = np.arange(len(f)) * HOP_S
    return F0Track(times, f, p, f"crepe-{model}")


def default_crepe_model() -> str:
    return os.environ.get("SWARA_CREPE_MODEL", "full")


def pyin_f0(y: np.ndarray, sr: int) -> F0Track:
    import librosa

    target = 22050
    x = librosa.resample(y.astype(np.float32), orig_sr=sr, target_sr=target) if sr != target else y
    hop = int(target * HOP_S)
    f, voiced, prob = librosa.pyin(x, fmin=FMIN, fmax=FMAX, sr=target, hop_length=hop, frame_length=2048)
    f = np.where(voiced, f, np.nan)
    times = np.arange(len(f)) * HOP_S
    return F0Track(times, f, np.nan_to_num(prob), "pyin")


def track(y: np.ndarray, sr: int, method: str = "crepe", model: str | None = None,
          progress: Callable[[float, str], None] | None = None) -> F0Track:
    """Track f0 of mono audio `y` (method 'crepe' with model 'full'|'tiny', or 'pyin'). Falls back to pyin."""
    if y.ndim == 2:
        y = y.mean(axis=1)
    tr: F0Track | None = None
    if method == "crepe":
        try:
            tr = crepe_f0(y, sr, model=model, progress=progress)
        except Exception as exc:
            log.warning("torchcrepe failed (%s); falling back to pyin", exc)
    if tr is None:
        tr = pyin_f0(y, sr)
    tr.energy = frame_energy(y, sr, len(tr.f0))
    return tr
