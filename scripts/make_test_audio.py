"""Deterministic synthetic test audio with known ground truth.

- sine(): a pure tone (pitch-shift tests)
- synth_voice(): a harmonic "voice" singing swaras over a known Sa, with vibrato, glides
  between notes and silences; returns the audio plus the true notes
- tanpura(): a Sa–Pa–Sa' drone
- song_mix(): voice + drone + simple chord accompaniment, as a stereo "song"

Run as a script to write examples to data/test_audio/.
"""

from __future__ import annotations

import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

SR = 44100


@dataclass
class TrueNote:
    start: float
    end: float
    semitone: int  # relative to Sa (can be negative or >= 12 for other octaves)


def sine(freq: float, seconds: float, sr: int = SR, amp: float = 0.5) -> np.ndarray:
    t = np.arange(int(seconds * sr)) / sr
    return (amp * np.sin(2 * np.pi * freq * t)).astype(np.float32)


def _harmonic(phase: np.ndarray, n_harm: int = 10, wave: str = "saw") -> np.ndarray:
    out = np.zeros_like(phase)
    for h in range(1, n_harm + 1):
        if wave == "sine" and h > 1:
            break
        out += np.sin(h * phase) / (h if wave == "saw" else h * h)
    return out


def synth_voice(
    notes: list[tuple[int | None, float]],
    sa_hz: float,
    sr: int = SR,
    vibrato_cents: float = 15.0,
    vibrato_hz: float = 5.5,
    glide_s: float = 0.06,
    wave: str = "saw",
    amp: float = 0.4,
    seed: int = 0,
) -> tuple[np.ndarray, list[TrueNote]]:
    """Render a monophonic line. `notes` = [(semitone above Sa or None for silence, seconds), ...].

    Consecutive voiced notes are joined by a linear glide of `glide_s` seconds (taken from the start
    of the next note); the ground-truth note covers the note's full duration.
    """
    rng = np.random.default_rng(seed)
    total = sum(int(d * sr) for _, d in notes)
    cents = np.full(total, np.nan)
    dips = np.ones(total)
    truth: list[TrueNote] = []
    pos = 0
    prev: int | None = None
    for semi, dur in notes:
        n = int(dur * sr)
        if semi is not None:
            seg = np.full(n, semi * 100.0)
            if prev is not None and prev != semi:
                g = min(int(glide_s * sr), n // 3)
                seg[:g] = np.linspace(prev * 100.0, semi * 100.0, g)
            elif prev == semi:  # same swara sung again: a short loudness dip (re-attack)
                d = int(0.06 * sr)
                dips[pos:pos + d] = np.minimum(dips[pos:pos + d], np.abs(np.linspace(-1, 1, d)) * 0.9 + 0.05)
            cents[pos:pos + n] = seg
            truth.append(TrueNote(pos / sr, (pos + n) / sr, semi))
        prev = semi
        pos += n
    t = np.arange(total) / sr
    vib = vibrato_cents * np.sin(2 * np.pi * vibrato_hz * t + rng.uniform(0, 2 * np.pi))
    voiced = ~np.isnan(cents)
    f = sa_hz * 2 ** ((np.nan_to_num(cents) + vib) / 1200.0)
    phase = 2 * np.pi * np.cumsum(f) / sr
    y = _harmonic(phase, wave=wave)
    env = voiced.astype(float)
    k = int(0.01 * sr)  # 10 ms fades at note boundaries to avoid clicks
    env = np.convolve(env, np.ones(k) / k, mode="same") * dips
    y = amp * y / (np.abs(y).max() or 1) * env
    y += rng.normal(0, 1e-4, total)  # tiny noise floor
    return y.astype(np.float32), truth


def tanpura(sa_hz: float, seconds: float, sr: int = SR, amp: float = 0.25) -> np.ndarray:
    t = np.arange(int(seconds * sr)) / sr
    y = np.zeros_like(t)
    for ratio, a in ((1.0, 1.0), (1.5, 0.6), (2.0, 0.7), (0.5, 0.5)):
        for h in range(1, 12):
            y += a / h * np.sin(2 * np.pi * sa_hz * ratio * h * t)
    return (amp * y / np.abs(y).max()).astype(np.float32)


def song_mix(sa_hz: float = 146.83, seconds: float = 8.0, sr: int = SR) -> np.ndarray:
    """A stereo toy song: voice in the centre, drone + chords spread left/right."""
    pattern = [(0, 0.5), (2, 0.5), (4, 0.5), (5, 0.5), (7, 1.0), (None, 0.25), (7, 0.5), (4, 0.5), (0, 1.0)]
    reps = int(np.ceil(seconds / sum(d for _, d in pattern)))
    voice, _ = synth_voice(pattern * reps, sa_hz * 2, sr=sr)
    n = int(seconds * sr)
    voice = voice[:n]
    drone = tanpura(sa_hz, seconds, sr)[:n]
    t = np.arange(n) / sr
    chord = sum(np.sin(2 * np.pi * sa_hz * r * t) for r in (1, 1.26, 1.5)) * 0.08 * (1 + np.sin(2 * np.pi * 2 * t)) / 2
    left = voice + 0.6 * drone + 0.8 * chord
    right = voice + 0.4 * drone + 0.4 * chord
    st = np.stack([left, right], axis=1)
    return (0.8 * st / np.abs(st).max()).astype(np.float32)


MAYAMALAVAGOWLA_AROHANAM = [0, 1, 4, 5, 7, 8, 11, 12]


def main() -> None:
    import soundfile as sf

    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "data" / "test_audio"
    out.mkdir(parents=True, exist_ok=True)
    sf.write(out / "a440.wav", sine(440, 3), SR)
    line: list[tuple[int | None, float]] = []
    for s in MAYAMALAVAGOWLA_AROHANAM + MAYAMALAVAGOWLA_AROHANAM[::-1]:
        line += [(s, 0.6), (None, 0.15)]
    y, truth = synth_voice(line, sa_hz=196.0)
    sf.write(out / "swara_voice.wav", y, SR)
    (out / "swara_voice.json").write_text(json.dumps({"sa_hz": 196.0, "notes": [asdict(n) for n in truth]}))
    sf.write(out / "toy_song.wav", song_mix(), SR)
    print(f"wrote test audio to {out}")


if __name__ == "__main__":
    main()
