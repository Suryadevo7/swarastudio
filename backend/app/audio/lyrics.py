"""Lyrics: LRC (tap-synced) and ASS (for the MP4 lyrics video). Pure functions."""

from __future__ import annotations

import re
from dataclasses import dataclass

LRC_LINE = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\](.*)")


@dataclass
class LyricLine:
    text: str
    time: float | None  # seconds at original speed; None = not synced yet


def split_lines(text: str) -> list[str]:
    """Pasted lyrics → non-empty trimmed lines."""
    return [ln.strip() for ln in text.replace("\r", "").split("\n") if ln.strip()]


def fmt_lrc_time(t: float) -> str:
    t = max(0.0, t)
    m = int(t // 60)
    s = t - 60 * m
    return f"{m:02d}:{s:05.2f}"


def to_lrc(lines: list[LyricLine], title: str = "", tempo: float = 1.0) -> str:
    """LRC text. Times are divided by `tempo` so they match a sped-up/slowed export."""
    head = [f"[ti:{title}]"] if title else []
    body = [f"[{fmt_lrc_time(ln.time / tempo)}]{ln.text}" for ln in lines if ln.time is not None]
    return "\n".join(head + ["[by:SwaraStudio]"] + body) + "\n"


def parse_lrc(text: str) -> list[LyricLine]:
    out = []
    for raw in text.splitlines():
        m = LRC_LINE.match(raw.strip())
        if m:
            out.append(LyricLine(m.group(3).strip(), int(m.group(1)) * 60 + float(m.group(2))))
    return sorted(out, key=lambda x: x.time or 0.0)


STYLE_FORMAT = (
    "Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
    "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
    "MarginL, MarginR, MarginV, Encoding"
)


def _ass_time(t: float) -> str:
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _ass_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace("{", "(").replace("}", ")")


def to_ass(
    lines: list[LyricLine], duration: float, tempo: float = 1.0, title: str = "", font: str = "Noto Sans"
) -> str:
    """ASS subtitles: current line large and highlighted, next line smaller and dim, title at the start."""
    synced = [ln for ln in lines if ln.time is not None]
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1280
PlayResY: 720

[V4+ Styles]
Format: {STYLE_FORMAT}
Style: Now,{font},64,&H0033CCFF,&H00FFFFFF,&H00301A3B,&H00000000,1,0,0,0,100,100,0,0,1,3,0,5,60,60,0,1
Style: Next,{font},44,&H00C0C0C0,&H00FFFFFF,&H00301A3B,&H00000000,0,0,0,0,100,100,0,0,1,2,0,2,60,60,200,1
Style: Title,{font},56,&H00FFFFFF,&H00FFFFFF,&H00301A3B,&H00000000,1,0,0,0,100,100,0,0,1,3,0,5,60,60,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []
    first = (synced[0].time or 0.0) / tempo if synced else duration
    if title and first > 1.0:
        ev.append(f"Dialogue: 0,{_ass_time(0)},{_ass_time(first)},Title,,0,0,0,,{_ass_escape(title)}")
    for i, ln in enumerate(synced):
        start = (ln.time or 0.0) / tempo
        end = (synced[i + 1].time or 0.0) / tempo if i + 1 < len(synced) else duration
        ev.append(f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Now,,0,0,0,,{_ass_escape(ln.text)}")
        if i + 1 < len(synced):
            ev.append(f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Next,,0,0,0,,{_ass_escape(synced[i + 1].text)}")
    return head + "\n".join(ev) + "\n"
