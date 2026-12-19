"""Audio → Western notation: notes, beats, quantisation and a music21 score (pure-ish functions)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

GRID = {8: 2, 16: 4}  # grid name → subdivisions per quarter note
TIME_SIGS = {"4/4": (4, 1.0), "3/4": (3, 1.0), "2/4": (2, 1.0), "6/8": (2, 1.5)}  # (beats/bar, quarters/beat)


@dataclass
class QNote:
    offset: float  # quarter notes from the start of the score
    dur: float  # quarter notes
    midis: list[int]  # one pitch (melody) or several (chord)
    start_s: float  # original timing, for MIDI and cursor sync
    end_s: float
    label: str | None = None  # lyric under the note (e.g. swara name)


def beat_track(y_mono: np.ndarray, sr: int) -> tuple[float, np.ndarray]:
    """Tempo (BPM) and beat times in seconds (librosa)."""
    import librosa

    x = librosa.resample(y_mono.astype(np.float32), orig_sr=sr, target_sr=22050) if sr != 22050 else y_mono
    tempo, beats = librosa.beat.beat_track(y=x, sr=22050, units="time", trim=False)
    bpm = float(np.atleast_1d(tempo)[0]) or 90.0
    if len(beats) < 2:
        period = 60.0 / bpm
        beats = np.arange(0, len(x) / 22050 + period, period)
    return fold_tempo(bpm, np.asarray(beats, dtype=float))


def fold_tempo(bpm: float, beats: np.ndarray, lo: float = 60.0, hi: float = 160.0) -> tuple[float, np.ndarray]:
    """Fix tempo octave errors so the score is readable: halve (keep every other beat) above `hi`,
    double (insert midpoints) below `lo`."""
    while bpm > hi and len(beats) > 3:
        beats, bpm = beats[::2], bpm / 2
    while bpm < lo and len(beats) > 1:
        mids = (beats[:-1] + beats[1:]) / 2
        beats, bpm = np.sort(np.concatenate([beats, mids])), bpm * 2
    return bpm, beats


def seconds_to_beats(t: np.ndarray | float | list[float], beats: np.ndarray) -> np.ndarray:
    """Map seconds to (fractional) beat numbers, extrapolating linearly before/after the tracked beats."""
    t = np.atleast_1d(np.asarray(t, dtype=float))
    period = float(np.median(np.diff(beats))) if len(beats) > 1 else 0.5
    idx = np.arange(len(beats), dtype=float)
    out = np.interp(t, beats, idx)
    out = np.where(t < beats[0], (t - beats[0]) / period, out)
    out = np.where(t > beats[-1], idx[-1] + (t - beats[-1]) / period, out)
    return out


def quantize(events: list[tuple[float, float, int]], beats: np.ndarray, grid: int = 16, time_sig: str = "4/4",
             mono: bool = True, labels: list[str | None] | None = None) -> list[QNote]:
    """Snap (start_s, end_s, midi) events to the beat grid. Returns notes in quarter-note units.

    mono=True: one note at a time (overlaps are cut). mono=False: notes with the same onset and
    duration become chords.
    """
    beats_per_bar, q_per_beat = TIME_SIGS[time_sig]
    step = 1.0 / GRID[grid]  # quarters
    if not events:
        return []
    starts = seconds_to_beats([e[0] for e in events], beats) * q_per_beat
    ends = seconds_to_beats([e[1] for e in events], beats) * q_per_beat
    qs = np.round(starts / step) * step
    qe = np.maximum(np.round(ends / step) * step, qs + step)
    bar = beats_per_bar * q_per_beat
    shift = -np.floor(qs.min() / bar) * bar if qs.min() < 0 else 0.0
    notes = [QNote(float(a + shift), float(b - a), [int(e[2])], float(e[0]), float(e[1]),
                   labels[i] if labels else None)
             for i, (a, b, e) in enumerate(zip(qs, qe, events, strict=True))]
    notes.sort(key=lambda n: (n.offset, -n.midis[0]))
    if mono:
        out: list[QNote] = []
        for n in notes:
            if out and n.offset <= out[-1].offset + 1e-9:
                continue  # same onset: keep the first (higher / earlier detected)
            if out and out[-1].offset + out[-1].dur > n.offset:
                out[-1].dur = n.offset - out[-1].offset
            out.append(n)
        return [n for n in out if n.dur >= step - 1e-9]
    chords: dict[tuple[float, float], QNote] = {}
    for n in notes:
        k = (n.offset, n.dur)
        if k in chords:
            if n.midis[0] not in chords[k].midis:
                chords[k].midis.append(n.midis[0])
        else:
            chords[k] = n
    return sorted(chords.values(), key=lambda n: n.offset)


def beat_map(beats: np.ndarray, time_sig: str, shift_q: float = 0.0) -> list[list[float]]:
    """[[quarter offset, seconds], ...] for each beat, for syncing the score cursor with audio."""
    _, q_per_beat = TIME_SIGS[time_sig]
    return [[round(i * q_per_beat + shift_q, 4), round(float(t), 4)] for i, t in enumerate(beats)]


def _spell(midi: int, k: Any) -> Any:
    """A music21 Pitch for `midi`, spelled to suit key `k` (flats in flat keys)."""
    from music21 import pitch

    p = pitch.Pitch(midi=midi)
    if k is not None and k.sharps < 0 and p.accidental is not None and p.accidental.name == "sharp":
        p = p.getEnharmonic() or p
    return p


def prefer_relative(k: Any, notes: list[QNote]) -> Any:
    """Major and relative minor share a signature; prefer the one whose tonic the melody ends (or starts) on."""
    rel = k.relative
    last, first = min(notes[-1].midis) % 12, min(notes[0].midis) % 12
    for pc in (last, first):
        if k.tonic.pitchClass == pc:
            return k
        if rel.tonic.pitchClass == pc:
            return rel
    return k


def build_score(notes: list[QNote], bpm: float, time_sig: str = "4/4", title: str = "", piano: bool = False,
                key_name: str | None = None, transpose: int = 0) -> Any:
    """A music21 Score with time signature, key signature (analysed if not given) and tempo."""
    from music21 import chord, clef, key, metadata, meter, note, stream, tempo

    sc = stream.Score()
    sc.metadata = metadata.Metadata(title=title or "Transcription", composer="SwaraStudio · auto draft")
    if piano:
        def hand(upper: bool) -> list[QNote]:
            out = []
            for n in notes:
                ms = [m for m in n.midis if (m >= 60) == upper]
                if ms:
                    out.append(QNote(n.offset, n.dur, ms, n.start_s, n.end_s, n.label))
            return out

        groups = [("Right hand", hand(True), clef.TrebleClef()), ("Left hand", hand(False), clef.BassClef())]
    else:
        groups = [("Melody", notes, clef.TrebleClef() if not notes or np.median([n.midis[0] for n in notes]) >= 55
                   else clef.BassClef())]
    tmp: Any = stream.Stream()
    for n in notes:
        for m in n.midis:
            tmp.append(note.Note(m))
    k = key.Key(key_name) if key_name else (tmp.analyze("key") if len(tmp.notes) else key.Key("C"))
    if not key_name and notes:
        k = prefer_relative(k, notes)
    for i, (name, group, cl) in enumerate(groups):
        part = stream.Part(id=f"P{i}")
        part.partName = name
        part.insert(0, cl)
        part.insert(0, meter.TimeSignature(time_sig))
        part.insert(0, key.KeySignature(k.sharps))
        if i == 0:
            # words instead of a note glyph (renders with ordinary fonts); playback tempo is kept
            mm: Any = tempo.MetronomeMark(text=f"Tempo {round(bpm)} BPM", numberSounding=round(bpm))
            mm.placement = "above"
            part.insert(0, mm)
        for n in group:
            if len(n.midis) == 1:
                el: Any = note.Note(_spell(n.midis[0], k), quarterLength=n.dur)
            else:
                el = chord.Chord([_spell(m, k) for m in sorted(n.midis)], quarterLength=n.dur)
            if n.label:
                el.lyric = n.label
            part.insert(n.offset, el)
        if not piano or group:
            sc.insert(0, part)
    out = sc.makeNotation()
    if transpose:
        out = out.transpose(transpose)
    return out, (k.transpose(transpose) if transpose else k)
