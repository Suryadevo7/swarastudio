"""Exports: MusicXML, MIDI (pretty_midi), PDF (MuseScore if installed, else Verovio → resvg → fpdf2)."""

from __future__ import annotations

import io
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from app.core.config import get_settings


def write_musicxml(score: Any, path: Path) -> None:
    from music21.musicxml.m21ToXml import GeneralObjectExporter

    data = GeneralObjectExporter(score).parse()
    path.write_bytes(data)


def write_midi(events: list[tuple[float, float, int]], path: Path, program: int = 0, bpm: float = 120.0) -> None:
    """MIDI with the real (unquantised) timing."""
    import pretty_midi

    pm = pretty_midi.PrettyMIDI(initial_tempo=bpm)
    inst = pretty_midi.Instrument(program=program)
    for s, e, m in events:
        inst.notes.append(pretty_midi.Note(velocity=90, pitch=int(m), start=float(s), end=float(max(e, s + 0.03))))
    pm.instruments.append(inst)
    pm.write(str(path))


def musescore_bin() -> str | None:
    for n in ("mscore", "musescore", "mscore4portable", "MuseScore4", "musescore4"):
        if shutil.which(n):
            return shutil.which(n)
    return None


def verovio_svgs(musicxml: Path, page_width: int = 2100, page_height: int = 2970) -> list[str]:
    import os

    import verovio

    tk = verovio.toolkit(False)
    tk.setResourcePath(os.path.join(os.path.dirname(verovio.__file__), "data"))
    tk.setOptions({"pageWidth": page_width, "pageHeight": page_height, "scale": 45, "footer": "none",
                   "breaks": "auto", "lyricSize": 4.0})
    if not tk.loadData(musicxml.read_text(encoding="utf-8")):
        raise RuntimeError("Verovio could not read the score")
    return [tk.renderToSVG(i) for i in range(1, tk.getPageCount() + 1)]


def score_pdf(musicxml: Path, pdf: Path) -> str:
    """Render a score PDF. Returns the engine used ('musescore' or 'verovio')."""
    ms = musescore_bin()
    if ms:
        proc = subprocess.run([ms, "-o", str(pdf), str(musicxml)], capture_output=True, timeout=300)
        if proc.returncode == 0 and pdf.exists():
            return "musescore"
    import resvg_py
    from fpdf import FPDF

    doc = FPDF(format="A4")
    doc.set_auto_page_break(False)
    for svg in verovio_svgs(musicxml):
        png = bytes(resvg_py.svg_to_bytes(svg_string=svg, zoom=3, background="#ffffff",
                                          font_dirs=[str(get_settings().fonts_dir)], font_family="Noto Sans",
                                          serif_family="Noto Sans"))
        doc.add_page()
        doc.image(io.BytesIO(png), x=0, y=0, w=210)
    doc.output(str(pdf))
    return "verovio"


def font_path(name: str) -> Path:
    return get_settings().fonts_dir / f"{name}-Regular.ttf"


def require_fonts() -> None:
    """Make sure the Noto fonts used in PDFs are present (downloading them once if needed)."""
    from app.audio import models
    from app.core.errors import SwaraError

    if models.fonts_ready():
        return
    try:
        models.download_fonts()
    except OSError:
        raise SwaraError("fonts_missing", "The fonts for PDF files are not downloaded yet. Open 'Models' and "
                         "press Download (needs internet once).") from None


def tmpdir() -> tempfile.TemporaryDirectory[str]:
    return tempfile.TemporaryDirectory()
