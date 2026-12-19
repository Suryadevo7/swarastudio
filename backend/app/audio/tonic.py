"""Tonic (Sa) detection: Essentia TonicIndianArtMusic + a pitch-histogram fallback + our own confidence.

Essentia returns only a frequency, so confidence comes from (a) agreement between the two methods and
(b) how clearly the Sa+Pa peaks stand out in the folded vocal pitch histogram. It is always a guess.
"""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np

from app.transcription.pitch import describe_sa, hz_to_midi, midi_to_hz

log = logging.getLogger(__name__)

PA_CENTS = 702


def folded_histogram(f0_hz: np.ndarray, smooth_cents: float = 12.0, weights: np.ndarray | None = None) -> np.ndarray:
    """1200-bin pitch-class histogram (bin 0 = C), circularly Gaussian-smoothed, normalised to sum 1."""
    f = np.asarray(f0_hz, dtype=float)
    ok = np.isfinite(f) & (f > 0)
    if not ok.any():
        return np.zeros(1200)
    c = np.mod(np.array([hz_to_midi(x) * 100.0 for x in f[ok]]), 1200.0)
    w = None if weights is None else np.asarray(weights, dtype=float)[ok]
    h, _ = np.histogram(c, bins=1200, range=(0, 1200), weights=w)
    k = np.arange(-60, 61)
    kern = np.exp(-0.5 * (k / smooth_cents) ** 2)
    h = np.real(np.fft.ifft(np.fft.fft(h) * np.fft.fft(np.roll(np.pad(kern, (0, 1200 - len(kern))), -60))))
    h = np.clip(h, 0, None)
    return h / (h.sum() or 1.0)


def _peaks(score: np.ndarray, n: int, min_sep: int = 60) -> list[int]:
    order = np.argsort(score)[::-1]
    picked: list[int] = []
    for i in order:
        if all(min(abs(i - j), 1200 - abs(i - j)) >= min_sep for j in picked):
            picked.append(int(i))
        if len(picked) == n:
            break
    return picked


def sa_scores(hist: np.ndarray) -> np.ndarray:
    """Score for each pitch-class bin as Sa: strength of the Sa peak plus the Pa peak (+702 cents)."""
    return hist + np.roll(hist, -PA_CENTS)


def choose_octave(pc_cents: float, f0_hz: np.ndarray, fmin: float = 100.0, fmax: float = 375.0) -> float:
    """Pick the octave of a Sa pitch class (in fmin..fmax) that puts the melody's median ~ Ma–Pa above Sa."""
    f = np.asarray(f0_hz, dtype=float)
    f = f[np.isfinite(f) & (f > 0)]
    cands = [midi_to_hz(pc_cents / 100.0 + 12 * k) for k in range(0, 10)]
    cands = [c for c in cands if fmin <= c <= fmax] or [min(cands, key=lambda c: abs(c - 180.0))]
    if len(f) == 0:
        return cands[0]
    med = float(np.median(f))
    return min(cands, key=lambda c: abs(1200 * np.log2(med / c) - 500.0))


def histogram_tonic(f0_hz: np.ndarray, fmin: float = 100.0, fmax: float = 375.0) -> tuple[float, float, list[float]]:
    """Fallback Sa estimate from a vocal f0 track. Returns (sa_hz, salience 0..1, alternative Sa Hz)."""
    hist = folded_histogram(f0_hz)
    if hist.sum() == 0:
        raise ValueError("no voiced frames")
    score = sa_scores(hist)
    top = _peaks(score, 3)
    best = top[0]
    second = score[top[1]] if len(top) > 1 else 0.0
    salience = float(1.0 - second / score[best]) if score[best] > 0 else 0.0
    sa = choose_octave(best, f0_hz, fmin, fmax)
    alts = [choose_octave(t, f0_hz, fmin, fmax) for t in top[1:]]
    return sa, salience, alts


def essentia_tonic(y_mono: np.ndarray, sr: int) -> float | None:
    """Essentia TonicIndianArtMusic on the full mix (expects 44.1 kHz). None if Essentia is unavailable."""
    try:
        import essentia.standard as es
    except Exception:
        return None
    x = y_mono.astype(np.float32)
    if sr != 44100:
        import librosa

        x = librosa.resample(x, orig_sr=sr, target_sr=44100)
    try:
        return float(es.TonicIndianArtMusic()(x))
    except Exception as exc:
        log.warning("essentia tonic failed: %s", exc)
        return None


def pc_distance(a_hz: float, b_hz: float) -> float:
    """Distance in cents between two frequencies ignoring octave (0..600)."""
    d = abs(1200 * np.log2(a_hz / b_hz)) % 1200
    return float(min(d, 1200 - d))


@dataclass
class TonicResult:
    sa_hz: float
    method: str  # "essentia" | "histogram" | "manual"
    confidence: float
    label: str  # High | Medium | Low
    essentia_hz: float | None = None
    histogram_hz: float | None = None
    alternatives: list[float] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["name"] = asdict(describe_sa(self.sa_hz))
        d["alternative_names"] = [asdict(describe_sa(a)) for a in self.alternatives]
        return d


def confidence_label(c: float) -> str:
    return "High" if c >= 0.75 else "Medium" if c >= 0.5 else "Low"


def detect_tonic(mix_mono: np.ndarray | None, sr: int, vocal_f0: np.ndarray | None,
                 use_essentia: bool = True) -> TonicResult:
    """Combine Essentia (if installed) and the histogram estimator into one Sa with a confidence."""
    ess = essentia_tonic(mix_mono, sr) if (use_essentia and mix_mono is not None) else None
    hist_hz: float | None = None
    salience = 0.0
    alts: list[float] = []
    if vocal_f0 is not None and np.isfinite(vocal_f0).sum() > 50:
        try:
            hist_hz, salience, alts = histogram_tonic(vocal_f0)
        except ValueError:
            pass
    if ess is not None and hist_hz is not None:
        agree = pc_distance(ess, hist_hz) <= 30
        conf = 0.85 + 0.1 * salience if agree else 0.45
        extra = [] if agree else [hist_hz]
        return TonicResult(ess, "essentia", round(min(conf, 0.98), 2), confidence_label(conf), ess, hist_hz,
                           extra + [a for a in alts if pc_distance(a, ess) > 30][:2])
    if ess is not None:
        return TonicResult(ess, "essentia", 0.6, "Medium", ess, None, [])
    if hist_hz is not None:
        conf = 0.3 + 0.5 * salience
        return TonicResult(hist_hz, "histogram", round(conf, 2), confidence_label(conf), None, hist_hz, alts)
    raise ValueError("Could not find any singing to detect Sa from.")
