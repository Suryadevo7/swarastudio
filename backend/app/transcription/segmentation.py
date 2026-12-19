"""Note segmentation from a pitch track (pure functions).

A note is a stable region: consecutive voiced frames within ±`tolerance` cents of one allowed pitch
(a semitone on the grid), lasting at least `min_dur`. Voiced frames between two stable regions
(glides, oscillations) are attached to the preceding note and flagged as an ornament:
"meend" for a mostly one-way glide, "gamaka" for an oscillation. A silence (unvoiced gap) or a dip in
loudness always starts a new note, even when the same pitch is sung again.

Pitches are in cents relative to a reference (Sa for swaras, MIDI 0 for Western notes).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np


@dataclass
class Note:
    start: float  # seconds
    end: float
    semitone: int  # semitones above the reference (may be negative / > 11)
    cents_mean: float  # mean deviation from the grid pitch, in cents (stable part)
    short: bool = False  # shorter than min_dur (shown in Detailed mode only)
    ornament: str | None = None  # None | "meend" | "gamaka" (movement after the stable part)
    stable_end: float = 0.0  # end of the stable part (ornament runs from here to `end`)
    pitch_trace: list[float] = field(default_factory=list)  # not serialised by default

    @property
    def duration(self) -> float:
        return self.end - self.start

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d.pop("pitch_trace")
        d["duration"] = round(self.duration, 3)
        for k in ("start", "end", "stable_end", "cents_mean"):
            d[k] = round(d[k], 3)
        return d


@dataclass(frozen=True)
class SegParams:
    tolerance: float = 40.0  # cents
    min_dur: float = 0.10  # seconds, main notes
    min_short: float = 0.04  # seconds, shortest "short note" kept in Detailed mode
    bridge: float = 0.06  # seconds of off-grid wobble inside a note that does not break it (vibrato)
    min_silence: float = 0.03  # seconds of unvoiced frames that split notes
    dip_ratio: float = 0.5  # loudness below this fraction of the peaks on BOTH sides = a dip (re-attack)
    min_meend: float = 0.10  # seconds: shorter one-way slides are ordinary note changes, not flagged


def nearest_allowed(cents: np.ndarray, allowed: Iterable[int] | None) -> np.ndarray:
    """Nearest allowed semitone (any octave) for each cents value. allowed = pitch classes 0..11 or None (all)."""
    semis = np.round(cents / 100.0)
    if allowed is None:
        return semis
    pcs = np.array(sorted({int(a) % 12 for a in allowed}))
    base = np.floor(cents / 1200.0) * 12
    cands = np.concatenate([base[:, None] + pcs[None, :] + 12 * k for k in (-1, 0, 1)], axis=1)
    idx = np.argmin(np.abs(cands * 100.0 - cents[:, None]), axis=1)
    return cands[np.arange(len(cents)), idx]


def _runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """[start, end) index ranges where mask is True."""
    if not mask.any():
        return []
    d = np.diff(np.concatenate([[0], mask.astype(np.int8), [0]]))
    return list(zip(np.where(d == 1)[0], np.where(d == -1)[0], strict=True))


def _classify_ornament(trace: np.ndarray) -> str:
    """'gamaka' if the movement changes direction (oscillates) by >= 30 cents, else 'meend'."""
    t = trace[np.isfinite(trace)]
    if len(t) < 3:
        return "meend"
    turns = 0
    direction = 0
    anchor = t[0]
    for x in t[1:]:
        delta = x - anchor
        if abs(delta) >= 30:
            d = 1 if delta > 0 else -1
            if direction and d != direction:
                turns += 1
            direction = d
            anchor = x
    return "gamaka" if turns >= 1 else "meend"


def segment(
    times: np.ndarray,
    cents: np.ndarray,
    allowed: Iterable[int] | None = None,
    params: SegParams = SegParams(),
    energy: np.ndarray | None = None,
) -> list[Note]:
    """Segment a pitch track (cents relative to the reference, NaN = unvoiced) into notes."""
    n = len(cents)
    if n == 0:
        return []
    hop = float(np.median(np.diff(times))) if n > 1 else 0.01
    voiced = np.isfinite(cents)
    c = np.where(voiced, cents, 0.0)
    grid = nearest_allowed(c, allowed)
    dev = c - grid * 100.0
    stable = voiced & (np.abs(dev) <= params.tolerance)

    # loudness dips split notes (re-attack of the same swara)
    dip = np.zeros(n, dtype=bool)
    if energy is not None and len(energy) == n:
        win = max(1, int(0.25 / hop))
        e = np.nan_to_num(np.asarray(energy, dtype=float))
        from scipy.ndimage import maximum_filter1d

        # running max over the previous / following `win` frames
        before = maximum_filter1d(e, size=win, origin=(win - 1) // 2)
        after = maximum_filter1d(e, size=win, origin=-(win // 2))
        dip = e < params.dip_ratio * np.maximum(np.minimum(before, after), 1e-9)

    # label each stable frame with its grid pitch; -inf where not stable
    label = np.where(stable & ~dip, grid, np.nan)

    # bridge short unstable gaps (vibrato excursions) between frames of the same pitch while voiced
    max_bridge = int(round(params.bridge / hop))
    i = 0
    while i < n:
        if np.isnan(label[i]) and i > 0 and not np.isnan(label[i - 1]):
            j = i
            while j < n and np.isnan(label[j]) and voiced[j] and not dip[j] and j - i < max_bridge:
                j += 1
            if j < n and j - i <= max_bridge and not np.isnan(label[j]) and label[j] == label[i - 1] \
                    and voiced[i:j].all():
                label[i:j] = label[i - 1]
            i = max(j, i + 1)
        else:
            i += 1

    # contiguous same-label runs → candidate notes
    cands: list[tuple[int, int, int]] = []
    start = None
    for k in range(n + 1):
        cur = label[k] if k < n else np.nan
        prev = label[k - 1] if k > 0 else np.nan
        same = k > 0 and not np.isnan(cur) and not np.isnan(prev) and cur == prev
        if start is not None and not same:
            cands.append((start, k, int(prev)))
            start = None
        if k < n and not np.isnan(cur) and start is None:
            start = k

    min_frames = params.min_dur / hop
    min_short = params.min_short / hop
    notes: list[Note] = []
    for a, b, s in cands:
        length = b - a
        if length < min_short:
            continue
        seg_dev = dev[a:b][stable[a:b]]
        notes.append(Note(
            start=float(times[a]), end=float(times[b - 1] + hop), semitone=s,
            cents_mean=float(seg_dev.mean()) if len(seg_dev) else 0.0,
            short=length < min_frames, stable_end=float(times[b - 1] + hop),
            pitch_trace=[float(x) for x in cents[a:b]],
        ))

    min_sil = max(1, int(round(params.min_silence / hop)))
    notes = _absorb_oscillation(notes, voiced, times, hop, min_sil)
    notes = _absorb_passing(notes, voiced, times, hop, min_sil)

    # attach voiced transitions (glides/oscillations) to the preceding note
    for k, note in enumerate(notes):
        a = int(round((note.end - times[0]) / hop))
        nxt = int(round((notes[k + 1].start - times[0]) / hop)) if k + 1 < len(notes) else n
        j = a
        unv = 0
        while j < nxt:
            if not voiced[j] or dip[j]:
                unv += 1
                if unv >= min_sil:
                    j -= unv - 1
                    break
            else:
                unv = 0
            j += 1
        if j > a and voiced[a:j].any():
            trace = cents[a:j]
            if np.nanmax(np.abs(trace - note.semitone * 100.0)) > params.tolerance:
                kind = _classify_ornament(np.concatenate([[note.semitone * 100.0], trace]))
                if kind == "gamaka" or (j - a) * hop >= params.min_meend:
                    note.ornament = kind
                note.end = float(times[min(j, n - 1)])
                note.pitch_trace.extend(float(x) for x in trace)
    return notes


def _continuous(voiced: np.ndarray, a: int, b: int, min_sil: int) -> bool:
    """True if frames [a, b) contain no unvoiced run of min_sil frames or more."""
    run = 0
    for v in voiced[max(0, a):max(0, b)]:
        run = 0 if v else run + 1
        if run >= min_sil:
            return False
    return True


def _absorb_oscillation(notes: list[Note], voiced: np.ndarray, times: np.ndarray, hop: float,
                        min_sil: int) -> list[Note]:
    """Drop short notes that merely touch the neighbouring main notes' pitches during a continuous
    oscillation (kampita-style gamaka); they become part of the ornament. Short notes on a *different*
    pitch (kan swaras, fast passages) are kept."""
    idx = lambda t: int(round((t - times[0]) / hop))  # noqa: E731
    out: list[Note] = []
    for i, n in enumerate(notes):
        if n.short:
            prev = next((m for m in reversed(out) if not m.short), None)
            nxt = next((m for m in notes[i + 1:] if not m.short), None)
            pitches = {m.semitone for m in (prev, nxt) if m is not None}
            if prev is not None and n.semitone in pitches and _continuous(voiced, idx(prev.end), idx(n.start), min_sil):
                continue
        out.append(n)
    return out


def _absorb_passing(notes: list[Note], voiced: np.ndarray, times: np.ndarray, hop: float, min_sil: int,
                    sweep: float = 50.0) -> list[Note]:
    """Drop short "notes" that are only a slow slide (meend) passing through intermediate pitches.

    A passing note lies strictly between the main notes before and after it, the voice never stops, and
    its pitch keeps moving (it sweeps at least `sweep` cents in the slide's direction). Short notes that
    hold still (fast sung passages) are kept. The slide then becomes the previous note's ornament.
    """
    idx = lambda t: int(round((t - times[0]) / hop))  # noqa: E731
    out: list[Note] = []
    i = 0
    while i < len(notes):
        n = notes[i]
        if not n.short or not out or out[-1].short:
            out.append(n)
            i += 1
            continue
        j = i
        while j < len(notes) and notes[j].short:
            j += 1
        prev, nxt = out[-1], notes[j] if j < len(notes) else None
        run = notes[i:j]
        ok = nxt is not None and _continuous(voiced, idx(prev.end), idx(nxt.start), min_sil)
        if ok and nxt is not None:
            direction = np.sign(nxt.semitone - prev.semitone)
            lo, hi = sorted((prev.semitone, nxt.semitone))
            semis = [m.semitone for m in run]
            ok = direction != 0 and all(lo < s < hi for s in semis) \
                and all(np.sign(b - a) == direction for a, b in zip([prev.semitone, *semis], semis, strict=False))
            if ok:  # the pitch keeps moving: the whole run sweeps ~`sweep` cents per passing note
                tr = np.concatenate([np.array(m.pitch_trace) for m in run])
                tr = tr[np.isfinite(tr)]
                ok = len(tr) >= 3 and (tr[-1] - tr[0]) * direction >= sweep * len(run) * 0.8 \
                    and float(np.median(np.abs(np.diff(tr)))) >= 6.0 * hop / 0.01  # moving, not held
        if ok:
            i = j  # skip the passing notes; the transition is attached to `prev` below
        else:
            out.extend(run)
            i = j
    return out


def estimate_tuning(cents: np.ndarray) -> float:
    """Global tuning offset in cents (-50..50): circular mean of deviations from the nearest semitone."""
    c = cents[np.isfinite(cents)]
    if len(c) == 0:
        return 0.0
    ang = 2 * np.pi * c / 100.0
    off = np.angle(np.mean(np.exp(1j * ang))) * 100.0 / (2 * np.pi)
    return float(off)


def main_notes(notes: list[Note]) -> list[Note]:
    """Simple mode: drop short notes."""
    return [x for x in notes if not x.short]


def note_accuracy(pred: list[tuple[float, float, int]], truth: list[tuple[float, float, int]],
                  onset_tol: float = 0.15) -> float:
    """Fraction of notes matched one-to-one (same pitch, onset within onset_tol, ≥50% overlap).

    Score = matches / max(len(truth), len(pred)), so both misses and extra notes are penalised.
    """
    used: set[int] = set()
    matches = 0
    for ts, te, tp in truth:
        for i, (ps, pe, pp) in enumerate(pred):
            if i in used or pp != tp or abs(ps - ts) > onset_tol:
                continue
            overlap = min(te, pe) - max(ts, ps)
            if overlap >= 0.5 * (te - ts):
                used.add(i)
                matches += 1
                break
    denom = max(len(truth), len(pred))
    return matches / denom if denom else 1.0
