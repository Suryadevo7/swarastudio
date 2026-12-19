"""Call basic-pitch (ONNX) in its isolated venv via subprocess. See CLAUDE.md for why it's isolated."""

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path

from app.core.config import REPO_ROOT, get_settings
from app.core.errors import SwaraError

RUNNER = REPO_ROOT / "backend" / "bp_runner" / "runner.py"
NoteEvent = tuple[float, float, int, float]  # start, end, midi, amplitude


def run_basic_pitch(wav: Path, onset: float = 0.5, frame: float = 0.3, min_ms: float = 80.0) -> list[NoteEvent]:
    """Polyphonic note events for an audio file."""
    py = get_settings().basic_pitch_python
    if not py.exists():
        raise SwaraError("basic_pitch_missing",
                         "The note-detection helper isn't installed. Run 'make setup' on the computer.", 500)
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "notes.json"
        proc = subprocess.run([str(py), "-I", str(RUNNER), str(wav), str(out), str(onset), str(frame), str(min_ms)],
                              capture_output=True, text=True, timeout=3600)
        if proc.returncode != 0 or not out.exists():
            raise SwaraError("basic_pitch_failed", f"Note detection failed: {proc.stderr[-300:]}", 500)
        return [tuple(n) for n in json.loads(out.read_text())["notes"]]  # type: ignore[misc]


def monophonic(events: list[NoteEvent]) -> list[NoteEvent]:
    """Keep one note at a time: at any overlap the louder note wins; the earlier one is cut short."""
    out: list[NoteEvent] = []
    for ev in sorted(events, key=lambda e: (e[0], -e[3])):
        if out and ev[0] < out[-1][1]:
            prev = out[-1]
            if ev[3] > prev[3] and ev[0] - prev[0] >= 0.05:
                out[-1] = (prev[0], ev[0], prev[2], prev[3])
                out.append(ev)
            elif ev[1] > prev[1] and ev[3] <= prev[3]:
                continue
            continue
        out.append(ev)
    return [e for e in out if e[1] - e[0] >= 0.03]
