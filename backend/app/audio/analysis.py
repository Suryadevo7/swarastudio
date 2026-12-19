"""Song analysis jobs (key, Sa, cached f0) and the key/tempo change job."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from app.audio import f0 as f0mod
from app.audio import io, key, pitch_shift, separation, tonic
from app.core.errors import SwaraError
from app.core.jobs import JobContext, handler
from app.core.storage import atomic_path, shifted_path, song_dir, source_wav
from app.transcription.pitch import describe_sa

STEM_PREFERENCE = ("2stem", "2stem_fast", "4stem")


def stem_path(song_id: str, stem: str) -> Path:
    """Path of a stem ('mix' = original song). Prefers the best-quality separation that has it."""
    if stem == "mix":
        return source_wav(song_id)
    seps = separation.list_separations(song_id)
    for mode in STEM_PREFERENCE:
        if mode in seps and stem in seps[mode]["stems"]:
            return song_dir(song_id) / seps[mode]["stems"][stem]
    raise SwaraError("needs_stems", "Please separate the voice from the music first (Stems tab).", 409)


def has_stem(song_id: str, stem: str) -> bool:
    try:
        stem_path(song_id, stem)
        return True
    except SwaraError:
        return False


def get_f0(song_id: str, stem: str = "vocals", progress: Any = None, model: str | None = None) -> f0mod.F0Track:
    """Cached f0 track for a stem (vocals by default). model: torchcrepe 'full' (default) or 'tiny'."""
    src = stem_path(song_id, stem)
    model = model or f0mod.default_crepe_model()
    cache = song_dir(song_id) / "f0" / f"{src.parent.name}-{stem}-{model}.npz"
    if cache.exists():
        with np.load(cache) as d:
            return f0mod.F0Track.from_npz(dict(d))
    y, sr = io.read_audio(src, mono=True)
    tr = f0mod.track(y, sr, model=model, progress=progress)
    with atomic_path(cache) as tmp:
        with open(tmp, "wb") as fh:
            np.savez_compressed(fh, **tr.to_npz())  # type: ignore[arg-type]
    return tr


def analysis_path(song_id: str) -> Path:
    return song_dir(song_id) / "analysis" / "analysis.json"


def sa_override_path(song_id: str) -> Path:
    return song_dir(song_id) / "analysis" / "sa_manual.json"


def read_analysis(song_id: str) -> dict[str, Any] | None:
    p = analysis_path(song_id)
    data = json.loads(p.read_text()) if p.exists() else None
    o = sa_override_path(song_id)
    if data is not None and o.exists():
        data["sa_manual"] = json.loads(o.read_text())
    return data


def current_sa(song_id: str) -> float | None:
    """The Sa to use: the user's manual choice if set, else the detected one."""
    o = sa_override_path(song_id)
    if o.exists():
        return float(json.loads(o.read_text())["sa_hz"])
    a = read_analysis(song_id)
    return float(a["tonic"]["sa_hz"]) if a and a.get("tonic") else None


def set_manual_sa(song_id: str, sa_hz: float | None) -> None:
    o = sa_override_path(song_id)
    if sa_hz is None:
        o.unlink(missing_ok=True)
        return
    o.parent.mkdir(parents=True, exist_ok=True)
    o.write_text(json.dumps({"sa_hz": sa_hz, "name": describe_sa(sa_hz).__dict__}))


@handler("analyze")
def analyze_job(ctx: JobContext) -> dict[str, Any]:
    """Detect the Western key and the Sa. Uses the vocal stem for the histogram method if available."""
    assert ctx.song_id
    sid = ctx.song_id
    use_vocals = has_stem(sid, "vocals")
    cached = read_analysis(sid)
    if cached and cached.get("used_vocals") == use_vocals:
        return cached
    ctx.progress(5, "Listening for the key…")
    mix, sr = io.read_audio(source_wav(sid), mono=True)
    k_src = io.read_audio(stem_path(sid, "instrumental"), mono=True)[0] if has_stem(sid, "instrumental") else mix
    western = key.estimate_key(k_src, sr)
    ctx.progress(25, "Following the melody…")
    track = get_f0(sid, "vocals" if use_vocals else "mix", progress=ctx.sub(25, 75))
    ctx.progress(75, "Finding Sa…")
    t = tonic.detect_tonic(mix, sr, track.f0)
    result = {"key": western, "tonic": t.to_dict(), "used_vocals": use_vocals}
    with atomic_path(analysis_path(sid)) as tmp:
        tmp.write_text(json.dumps(result))
    return read_analysis(sid) or result


@handler("shift")
def shift_job(ctx: JobContext) -> dict[str, Any]:
    """Change key (semitones + cents) and/or tempo of one or more stems. Cached per parameters."""
    assert ctx.song_id
    sid = ctx.song_id
    semis = int(ctx.params.get("semitones", 0))
    cents = int(ctx.params.get("cents", 0))
    tempo = float(ctx.params.get("tempo", 1.0))
    if not (-12 <= semis <= 12 and -50 <= cents <= 50 and 0.5 <= tempo <= 1.2):
        raise SwaraError("bad_params", "Key change must be within ±12 semitones and speed within 50–120%.")
    stems: list[str] = list(ctx.params.get("stems") or ["mix"])
    out: dict[str, str] = {}
    engines: set[str] = set()
    for i, stem in enumerate(stems):
        dst = shifted_path(sid, stem, semis, cents, tempo)
        if not dst.exists():
            ctx.progress(100 * i / len(stems), f"Changing {stem}…")
            y, sr = io.read_audio(stem_path(sid, stem))
            shifted, engine = pitch_shift.shift(y, sr, semis + cents / 100.0, tempo, formant=stem == "vocals")
            engines.add(engine)
            with atomic_path(dst) as tmp:
                io.write_wav(tmp, shifted, sr)
        out[stem] = str(dst.relative_to(song_dir(sid)))
    warning = ("Used the basic pitch engine (lower quality). Install Rubber Band for better sound."
               if "librosa" in engines else None)
    return {"files": out, "semitones": semis, "cents": cents, "tempo": tempo, "warning": warning}
