"""Western key estimate from audio (Krumhansl–Schmuckler on a CQT chromagram)."""

from __future__ import annotations

from typing import Any

import numpy as np

from app.transcription.pitch import NOTE_NAMES

MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])


def key_from_chroma(chroma_mean: np.ndarray) -> dict[str, Any]:
    """Correlate a 12-bin chroma profile with all 24 rotated key profiles."""
    results = []
    for mode, prof in (("major", MAJOR), ("minor", MINOR)):
        for pc in range(12):
            r = float(np.corrcoef(chroma_mean, np.roll(prof, pc))[0, 1])
            results.append((r, pc, mode))
    results.sort(reverse=True)
    r, pc, mode = results[0]
    return {
        "key": f"{NOTE_NAMES[pc]} {mode}", "tonic_pc": pc, "mode": mode, "confidence": round(max(0.0, r), 2),
        "alternatives": [f"{NOTE_NAMES[p]} {m}" for _, p, m in results[1:3]],
    }


def estimate_key(y_mono: np.ndarray, sr: int) -> dict[str, Any]:
    import librosa

    x = librosa.resample(y_mono.astype(np.float32), orig_sr=sr, target_sr=22050) if sr != 22050 else y_mono
    chroma = librosa.feature.chroma_cqt(y=x, sr=22050, hop_length=2048)
    return key_from_chroma(chroma.mean(axis=1))
