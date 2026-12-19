"""Sheet music job: melody (crepe → segmentation) or accompaniment (basic-pitch) → score + exports."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from app.audio import io
from app.audio.analysis import get_f0, stem_path
from app.core.errors import SwaraError
from app.core.jobs import JobContext, handler
from app.core.storage import params_hash, song_dir, source_wav
from app.transcription import basic_pitch, render, segmentation, western

ALGO_VERSION = 2  # bump when the transcription logic changes, so cached results are recomputed
BEATS_CACHE = f"beats-v{ALGO_VERSION}.json"


def get_beats(song_id: str) -> tuple[float, np.ndarray]:
    p = song_dir(song_id) / "analysis" / BEATS_CACHE
    if p.exists():
        d = json.loads(p.read_text())
        return float(d["bpm"]), np.array(d["beats"])
    y, sr = io.read_audio(source_wav(song_id), mono=True)
    bpm, beats = western.beat_track(y, sr)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"bpm": bpm, "beats": beats.tolist()}))
    return bpm, beats


def melody_events(song_id: str, stem: str, method: str, model: str | None, progress: Any,
                  params: segmentation.SegParams = segmentation.SegParams()) -> list[tuple[float, float, int]]:
    """Monophonic (start, end, midi) events from a stem."""
    if method == "basic-pitch":
        ev = basic_pitch.monophonic(basic_pitch.run_basic_pitch(stem_path(song_id, stem)))
        return [(s, e, m) for s, e, m, _ in ev]
    tr = get_f0(song_id, stem, progress=progress, model=model)
    with np.errstate(divide="ignore", invalid="ignore"):
        cents = 6900.0 + 1200.0 * np.log2(tr.f0 / 440.0)  # cents above MIDI 0
    tuning = segmentation.estimate_tuning(cents)
    notes = segmentation.main_notes(segmentation.segment(tr.times, cents - tuning, None, params, tr.energy))
    return [(n.start, n.end, n.semitone) for n in notes]


def out_dir(song_id: str, params: dict[str, Any]) -> Path:
    return song_dir(song_id) / "sheet" / params_hash({**params, "v": ALGO_VERSION})


@handler("western")
def western_job(ctx: JobContext) -> dict[str, Any]:
    assert ctx.song_id
    sid = ctx.song_id
    p = {"mode": "melody", "grid": 16, "time_sig": "4/4", "method": "crepe", "transpose": 0, "model": None,
         "stem": None, **ctx.params}
    mode, grid, ts = p["mode"], int(p["grid"]), p["time_sig"]
    if mode not in ("melody", "accompaniment") or grid not in western.GRID or ts not in western.TIME_SIGS:
        raise SwaraError("bad_params", "Unknown sheet music option.")
    stem = p["stem"] or ("vocals" if mode == "melody" else "instrumental")
    d = out_dir(sid, {**p, "stem": stem})
    info_path = d / "info.json"
    if info_path.exists():
        return json.loads(info_path.read_text())
    d.mkdir(parents=True, exist_ok=True)

    ctx.progress(2, "Finding the beat…")
    bpm, beats = get_beats(sid)
    if mode == "melody":
        events = melody_events(sid, stem, p["method"], p["model"], ctx.sub(5, 70))
        program = 0
    else:
        ctx.progress(10, "Listening for every note (this takes a while)…")
        ev = basic_pitch.run_basic_pitch(stem_path(sid, stem))
        events = [(s, e, m) for s, e, m, a in ev if a >= 0.25 and e - s >= 0.06]
        program = 0
    if not events:
        raise SwaraError("no_notes", "We couldn't hear any clear notes in this part of the song.")
    ctx.progress(75, "Writing the notes…")
    q = western.quantize(events, beats, grid, ts, mono=mode == "melody")
    from app.api.deps import load_song

    title = load_song(sid).title
    score, k = western.build_score(
        q, bpm, ts, title=title, piano=mode == "accompaniment", transpose=int(p["transpose"])
    )
    xml, mid, pdf = d / "score.musicxml", d / "score.mid", d / "score.pdf"
    render.write_musicxml(score, xml)
    shift = int(p["transpose"])
    render.write_midi([(s, e, m + shift) for s, e, m in events], mid, program=program, bpm=bpm)
    ctx.progress(88, "Making the PDF…")
    engine = render.score_pdf(xml, pdf)
    first_q = q[0].offset if q else 0.0
    first_beat_q = float(western.seconds_to_beats(q[0].start_s, beats)[0]) * western.TIME_SIGS[ts][1] if q else 0.0
    info = {
        "mode": mode, "stem": stem, "bpm": round(bpm, 1), "key": f"{k.tonic.name.replace('-', 'b')} {k.mode}",
        "time_sig": ts, "grid": grid, "transpose": shift, "notes": len(q), "pdf_engine": engine,
        "files": {"musicxml": str(xml.relative_to(song_dir(sid))), "midi": str(mid.relative_to(song_dir(sid))),
                  "pdf": str(pdf.relative_to(song_dir(sid)))},
        "beat_map": western.beat_map(beats, ts, shift_q=first_q - first_beat_q),
        "onsets": [[n.offset, round(n.start_s, 3)] for n in q],
    }
    info_path.write_text(json.dumps(info))
    return info
