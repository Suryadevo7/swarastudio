"""Swara transcription job, saved corrections, notation rendering and exports (thin I/O layer)."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np

from app.audio import analysis
from app.core.errors import SwaraError
from app.core.jobs import JobContext, handler
from app.core.storage import atomic_path, params_hash, song_dir
from app.transcription import notation, ragas, render, segmentation, swara, western
from app.transcription.pitch import describe_sa, hz_to_midi
from app.transcription.sheet_job import get_beats

ALGO_VERSION = 2
MAX_AUTO_TUNE = 30.0  # cents: largest correction applied to an auto-detected Sa


def run_dir(song_id: str, run: str) -> Path:
    if not run.isalnum():
        raise SwaraError("not_found", "That swara transcription was not found.", 404)
    return song_dir(song_id) / "swara" / run


def _scale(key: str | None, custom: str | None) -> ragas.Scale:
    try:
        return ragas.get_scale(key, custom)
    except KeyError:
        raise SwaraError("bad_params", "Unknown raga or scale.") from None
    except ValueError as e:
        raise SwaraError("bad_raga", f"Custom raga: {e}.") from None


@handler("swara")
def swara_job(ctx: JobContext) -> dict[str, Any]:
    """Pitch track → notes on the Sa grid (optionally limited to a raga's swaras) + scale suggestions."""
    assert ctx.song_id
    sid = ctx.song_id
    p: dict[str, Any] = {"scale": "all", "custom": None, "mode": "simple", "model": None, "stem": "vocals",
                         "tolerance": 40.0, **ctx.params}
    if p["mode"] not in ("simple", "detailed"):
        raise SwaraError("bad_params", "Unknown option.")
    scale = _scale(p["scale"], p["custom"])
    stem = p["stem"] if analysis.has_stem(sid, p["stem"]) else "mix"

    sa_hz = analysis.current_sa(sid)
    manual = analysis.sa_override_path(sid).exists()
    if sa_hz is None:
        ctx.progress(1, "Finding Sa first…")
        analysis.analyze_job(ctx)  # reports its own progress; only uses ctx.song_id
        sa_hz = analysis.current_sa(sid)
        if sa_hz is None:
            raise SwaraError("no_sa", "We couldn't find Sa. Please set it by hand in Key & Shruti.")

    run = params_hash({**p, "stem": stem, "sa": round(sa_hz, 2), "v": ALGO_VERSION})
    d = run_dir(sid, run)
    if (d / "run.json").exists():
        return _summary(sid, run)
    ctx.progress(40, "Following the voice…")
    track = analysis.get_f0(sid, stem, progress=ctx.sub(40, 90), model=p["model"])
    ctx.progress(90, "Naming the swaras…")
    with np.errstate(divide="ignore", invalid="ignore"):
        cents = 1200.0 * np.log2(track.f0 / sa_hz)
    tuning = 0.0
    if not manual:
        tuning = float(np.clip(segmentation.estimate_tuning(cents), -MAX_AUTO_TUNE, MAX_AUTO_TUNE))
    cents = cents - tuning
    params = segmentation.SegParams(tolerance=float(p["tolerance"]))
    free = segmentation.main_notes(segmentation.segment(track.times, cents, None, params, track.energy))
    if not free:
        raise SwaraError("no_notes", "We couldn't hear any clear singing in this song.")
    weights = ragas.pc_weights((n.semitone, n.duration) for n in free)
    suggestions = ragas.suggest_scales(weights)
    allowed = None if scale.kind == "chromatic" else scale.pcs
    notes = segmentation.segment(track.times, cents, allowed, params, track.energy)
    if p["mode"] == "simple":
        notes = segmentation.main_notes(notes)

    d.mkdir(parents=True, exist_ok=True)
    step = 2  # 20 ms contour points are plenty for drawing
    contour = {"times": [round(float(x), 3) for x in track.times[::step]],
               "cents": [None if not math.isfinite(c) else round(float(c), 1) for c in cents[::step]]}
    with atomic_path(d / "contour.json") as tmp:
        tmp.write_text(json.dumps(contour))
    data = {
        "run": run, "params": {**p, "stem": stem}, "sa_hz": round(sa_hz, 2), "sa_manual": manual,
        "sa": describe_sa(sa_hz).__dict__, "tuning_cents": round(tuning, 1), "scale": scale.to_dict(),
        "suggestions": [s.to_dict() for s in suggestions], "weights": [round(w, 4) for w in weights],
        "notes": [n.to_dict() for n in notes],
    }
    with atomic_path(d / "run.json") as tmp:
        tmp.write_text(json.dumps(data))
    return _summary(sid, run)


def _summary(sid: str, run: str) -> dict[str, Any]:
    data = load_run(sid, run)
    return {"run": run, "notes": len(data["notes"]), "scale": data["scale"]["name"]}


def load_run(song_id: str, run: str) -> dict[str, Any]:
    """The run with the user's saved corrections applied (`edited` tells whether there are any)."""
    d = run_dir(song_id, run)
    if not (d / "run.json").exists():
        raise SwaraError("not_found", "That swara transcription was not found. Please make it again.", 404)
    data: dict[str, Any] = json.loads((d / "run.json").read_text())
    edits = d / "edits.json"
    data["edited"] = edits.exists()
    if edits.exists():
        data["auto_notes"] = len(data["notes"])
        data["notes"] = json.loads(edits.read_text())
    return data


def save_edits(song_id: str, run: str, notes: list[dict[str, Any]] | None) -> dict[str, Any]:
    """Save corrected notes (None = undo all corrections)."""
    d = run_dir(song_id, run)
    load_run(song_id, run)
    p = d / "edits.json"
    if notes is None:
        p.unlink(missing_ok=True)
    else:
        clean: list[dict[str, Any]] = sorted(({"start": round(float(n["start"]), 3), "end": round(float(n["end"]), 3),
                         "semitone": int(n["semitone"]), "cents_mean": float(n.get("cents_mean", 0.0)),
                         "short": bool(n.get("short", False)), "ornament": n.get("ornament"),
                         "stable_end": float(n.get("stable_end", n["end"])),
                         "duration": round(float(n["end"]) - float(n["start"]), 3)}
                        for n in notes if float(n["end"]) > float(n["start"])), key=lambda n: float(n["start"]))
        with atomic_path(p) as tmp:
            tmp.write_text(json.dumps(clean))
    for f in (d / "exports").glob("*") if (d / "exports").exists() else []:
        f.unlink()
    return load_run(song_id, run)


# ---------------------------------------------------------------- notation


def _named(data: dict[str, Any], tradition: str, script: str, numbers: bool) -> list[dict[str, Any]]:
    sc = data["scale"]
    pcs = tuple(sc["pcs"]) if sc["kind"] != "chromatic" else None
    out = []
    for n in data["notes"]:
        sw = swara.to_swara(n["semitone"], tradition, pcs, sc.get("variants"), ornament=bool(n.get("ornament")),
                            short=bool(n.get("short")))
        out.append({**n, "swara": sw.to_dict(), "letter": swara.letter_text(sw, script, tradition),
                    "variant": swara.variant_text(sw, script, numbers),
                    "text": swara.swara_text(sw, script, tradition, numbers, plain=True)})
    return out


def build_notation(song_id: str, run: str, tradition: str = "carnatic", script: str = "latin", tala: str = "adi",
                   subdiv: int = 2, sam_shift: int = 0, numbers: bool = True) -> dict[str, Any]:
    if tradition not in ("carnatic", "hindustani") or script not in swara.SCRIPTS or tala not in notation.TALAS \
            or subdiv not in (1, 2, 4):
        raise SwaraError("bad_params", "Unknown notation option.")
    data = load_run(song_id, run)
    named = _named(data, tradition, script, numbers)
    _, beats = get_beats(song_id)
    t = notation.TALAS[tala]
    cycles = notation.layout([(n["start"], n["end"]) for n in named], beats, t, subdiv, sam_shift)
    prolong = swara.PROLONG[tradition]
    texts = [n["text"] for n in named]
    lines = [notation.cycle_text(c, texts, prolong) for c in cycles]
    sc = data["scale"]
    return {
        "run": run, "tradition": tradition, "script": script, "tala": t.to_dict(), "subdiv": subdiv,
        "sam_shift": sam_shift, "prolong": prolong, "rest": swara.REST, "edited": data["edited"],
        "sa": data["sa"], "sa_hz": data["sa_hz"], "tuning_cents": data["tuning_cents"], "scale": sc,
        "suggestions": data["suggestions"], "notes": named,
        "grid": swara.scale_names(sc["pcs"], tradition, script, sc.get("variants")),
        "cycles": [_cycle_json(c, t) for c in cycles], "lines": lines,
    }


def _cycle_json(c: notation.Cycle, t: notation.Tala) -> dict[str, Any]:
    return {"start": round(c.start_s, 3), "end": round(c.end_s, 3), "gap": c.gap,
            "angas": [{"mark": t.marks[i] if i < len(t.marks) else None,
                       "beats": [[{"kind": s.kind, "notes": s.notes, "note": s.note} for s in beat] for beat in anga]}
                      for i, anga in enumerate(c.angas)]}


# ---------------------------------------------------------------- exports

EXPORTS = {"txt": "text/plain; charset=utf-8", "pdf": "application/pdf", "mid": "audio/midi",
           "musicxml": "application/vnd.recordare.musicxml+xml"}


def export(song_id: str, run: str, fmt: str, title: str, **opts: Any) -> Path:
    """Write (or reuse) an export file and return its path."""
    if fmt not in EXPORTS:
        raise SwaraError("bad_params", "Unknown file type.")
    nt = build_notation(song_id, run, **opts)
    out = run_dir(song_id, run) / "exports" / f"{params_hash(opts)}.{fmt}"
    if out.exists():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    with atomic_path(out) as tmp:
        if fmt == "txt":
            tmp.write_text(notation_txt(nt, title), encoding="utf-8")
        elif fmt == "pdf":
            notation_pdf(nt, title, tmp)
        elif fmt == "mid":
            sa_m = hz_to_midi(nt["sa_hz"])
            events = [(n["start"], n["end"], int(round(sa_m + n["semitone"]))) for n in nt["notes"]]
            bpm, _ = get_beats(song_id)
            render.write_midi(events, tmp, bpm=bpm)
        else:
            _musicxml(song_id, nt, title, tmp)
    return out


def _header(nt: dict[str, Any], title: str) -> list[str]:
    sa = nt["sa"]
    sc = nt["scale"]
    scale = "all 12 notes (no raga chosen)" if sc["kind"] == "chromatic" else sc["name"]
    return [
        title,
        f"Sa = {sa['western']} · {sa['kattai']} kattai · {sa['hindustani']} · {sa['hz']} Hz",
        f"Raga / scale: {scale} · Tala: {nt['tala']['name']}",
        "Auto draft: please check by ear.",
    ]


def legend(nt: dict[str, Any]) -> str:
    p = nt["prolong"]
    s = f"{p} = hold the note · _ = rest · ~ = gamaka/meend · | = anga/vibhag · || = end of cycle"
    if nt["tradition"] == "hindustani":
        s += " · underline = komal · ' = tivra"
    return s + " · dot below = lower octave, dot above = upper octave"


def notation_txt(nt: dict[str, Any], title: str) -> str:
    out = _header(nt, title)
    out.append(legend(nt) + "  (in this text file: '.' after a swara = lower octave, '˙' = upper octave)")
    out.append("")
    for c, line in zip(nt["cycles"], nt["lines"], strict=True):
        out.append(f"[{_mmss(c['start'])}]  {line}")
    return "\n".join(out) + "\n"


def _mmss(t: float) -> str:
    t = max(0.0, t)
    return f"{int(t // 60)}:{int(t % 60):02d}"


SCRIPT_FONT = {"latin": "NotoSans", "devanagari": "NotoSansDevanagari", "malayalam": "NotoSansMalayalam",
               "tamil": "NotoSansTamil", "kannada": "NotoSansKannada", "telugu": "NotoSansTelugu"}


def notation_pdf(nt: dict[str, Any], title: str, path: Path) -> None:
    """A4 PDF: header, legend, one tala cycle per row (wrapped at anga boundaries), real octave dots."""
    from fpdf import FPDF

    render.require_fonts()
    doc = FPDF(format="A4")
    doc.set_margins(12, 12, 12)
    doc.set_auto_page_break(True, 14)
    fonts = render.font_path("NotoSans").parent
    doc.add_font("latin", fname=str(fonts / "NotoSans-Regular.ttf"))
    font = "latin"
    if nt["script"] != "latin":
        doc.add_font("script", fname=str(fonts / f"{SCRIPT_FONT[nt['script']]}-Regular.ttf"))
        font = "script"
        doc.set_fallback_fonts(["latin"])
    doc.set_text_shaping(True)
    doc.add_page()
    head = _header(nt, title)
    doc.set_font("latin", size=16)
    doc.cell(0, 9, head[0], new_x="LMARGIN", new_y="NEXT")
    doc.set_font("latin", size=10)
    for h in head[1:3]:
        doc.cell(0, 6, h, new_x="LMARGIN", new_y="NEXT")
    doc.set_text_color(160, 90, 0)
    doc.cell(0, 6, head[3], new_x="LMARGIN", new_y="NEXT")
    doc.set_text_color(90, 90, 90)
    doc.set_font("latin", size=8)
    doc.multi_cell(0, 4.5, legend(nt), new_x="LMARGIN", new_y="NEXT")
    doc.set_text_color(0, 0, 0)
    doc.ln(3)

    size = 13
    row_h = 13.0
    notes = nt["notes"]
    hind = nt["tradition"] == "hindustani"
    width = doc.w - doc.l_margin - doc.r_margin

    def slot_w(slot: dict[str, Any]) -> float:
        if slot["kind"] != "note":
            return doc.get_string_width(nt["prolong"]) + 2.2
        return sum(doc.get_string_width(notes[i]["letter"] + notes[i]["variant"]
                                        + ("~" if notes[i]["swara"]["ornament"] else "")) for i in slot["notes"]) + 2.2

    for c in nt["cycles"]:
        doc.set_font(font, size=size)
        if c["gap"]:
            doc.set_font("latin", size=9)
            doc.set_text_color(120, 120, 120)
            doc.cell(0, 7, f"{_mmss(c['start'])}   ( music )", new_x="LMARGIN", new_y="NEXT")
            doc.set_text_color(0, 0, 0)
            continue
        if doc.get_y() + row_h + 4 > doc.h - doc.b_margin:
            doc.add_page()
        doc.set_font("latin", size=7)
        doc.set_text_color(120, 120, 120)
        doc.text(doc.l_margin, doc.get_y() + 2.5, _mmss(c["start"]))
        doc.set_text_color(0, 0, 0)
        x = doc.l_margin + 9
        y = doc.get_y() + 4  # top of the text row
        for ai, anga in enumerate(c["angas"]):
            doc.set_font(font, size=size)
            aw = sum(sum(slot_w(s) for s in beat) + 1.8 for beat in anga["beats"]) + 5
            if x + aw > doc.l_margin + width and x > doc.l_margin + 10:
                y += row_h
                x = doc.l_margin + 9
                if y + row_h > doc.h - doc.b_margin:
                    doc.add_page()
                    y = doc.get_y()
            if hind and anga["mark"]:
                doc.set_font("latin", size=7)
                doc.set_text_color(150, 60, 0)
                doc.text(x, y + 0.5, anga["mark"])
                doc.set_text_color(0, 0, 0)
            for beat in anga["beats"]:
                for s in beat:
                    x = _draw_slot(doc, font, size, s, notes, nt["prolong"], nt["rest"], x, y)
                x += 1.8
            doc.set_font("latin", size=size)
            bar = " ||" if ai == len(c["angas"]) - 1 else " |"
            doc.text(x, y + 8, bar)
            x += doc.get_string_width(bar) + 2.5
        doc.set_y(y + row_h)
    doc.output(str(path))


def _draw_slot(doc: Any, font: str, size: int, s: dict[str, Any], notes: list[dict[str, Any]], prolong: str,
               rest: str, x: float, y: float) -> float:
    base = y + 8  # text baseline
    if s["kind"] != "note":
        doc.set_font("latin", size=size)
        t = prolong if s["kind"] == "hold" else rest
        doc.set_text_color(110, 110, 110)
        doc.text(x, base, t)
        doc.set_text_color(0, 0, 0)
        return x + doc.get_string_width(t) + 2.2
    for i in s["notes"]:
        n = notes[i]
        sw = n["swara"]
        doc.set_font(font, size=size)
        lw = doc.get_string_width(n["letter"])
        if sw["short"]:
            doc.set_text_color(90, 90, 90)
        doc.text(x, base, n["letter"])
        cx = x + lw / 2
        if sw["komal"]:
            doc.set_line_width(0.35)
            doc.line(x, base + 1.4, x + lw, base + 1.4)
        for k in range(abs(sw["octave"])):
            dy = (base + 2.4 + k * 1.3) if sw["octave"] < 0 else (base - 5.6 - k * 1.3)
            doc.ellipse(cx - 0.45, dy - 0.45, 0.9, 0.9, style="F")
        x += lw
        extra = n["variant"] + ("~" if sw["ornament"] else "")
        if extra:
            doc.set_font("latin", size=size - 4)
            doc.text(x + 0.2, base, extra)
            x += doc.get_string_width(extra) + 0.4
        doc.set_text_color(0, 0, 0)
    return x + 2.2


def _musicxml(song_id: str, nt: dict[str, Any], title: str, path: Path) -> None:
    """Staff notation relative to the real Sa pitch, with each swara as the lyric."""
    sa_m = hz_to_midi(nt["sa_hz"])
    named = nt["notes"]
    events = [(n["start"], n["end"], int(round(sa_m + n["semitone"]))) for n in named]
    labels: list[str | None] = [n["letter"] + n["variant"] for n in named]
    bpm, beats = get_beats(song_id)
    q = western.quantize(events, beats, 16, "4/4", mono=True, labels=labels)
    score, _ = western.build_score(q, bpm, "4/4", title=title)
    render.write_musicxml(score, path)
