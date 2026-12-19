"""Karaoke maker: instrumental (+ optional faint guide vocal) → key/tempo change → -14 LUFS → MP3/WAV/M4A/MP4."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import numpy as np

from app.audio import io, lyrics
from app.audio.analysis import shift_job, stem_path
from app.core.config import get_settings
from app.core.errors import SwaraError
from app.core.jobs import JobContext, handler
from app.core.storage import atomic_path, derived_path, params_hash, song_dir

FORMATS = ("mp3", "wav", "m4a", "mp4")
TARGET_LUFS = -14.0


def lyrics_path(song_id: str) -> Path:
    return song_dir(song_id) / "lyrics" / "lyrics.json"


def read_lyrics(song_id: str) -> list[lyrics.LyricLine]:
    p = lyrics_path(song_id)
    if not p.exists():
        return []
    return [lyrics.LyricLine(d["text"], d.get("time")) for d in json.loads(p.read_text())["lines"]]


def write_lyrics(song_id: str, lines: list[lyrics.LyricLine]) -> None:
    p = lyrics_path(song_id)
    with atomic_path(p) as tmp:
        tmp.write_text(json.dumps({"lines": [{"text": ln.text, "time": ln.time} for ln in lines]}, ensure_ascii=False))


def mix_karaoke(
    inst: np.ndarray, vocals: np.ndarray | None, guide: float, sr: int, lufs: float = TARGET_LUFS
) -> np.ndarray:
    """Instrumental + guide·vocals, normalised to `lufs` with a soft peak limiter."""
    y = inst.copy()
    if vocals is not None and guide > 0:
        n = min(len(y), len(vocals))
        y = y[:n] + guide * vocals[:n]
    return io.normalize_lufs(y, sr, lufs)


def ffmpeg_has_libass() -> bool:
    if not shutil.which("ffmpeg"):
        return False
    out = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True).stdout
    return " subtitles " in out


def render_mp4(audio_wav: Path, ass_text: str, dst: Path, duration: float) -> None:
    """Plain dark background + lyrics subtitles + the karaoke audio → H.264/AAC MP4."""
    if not ffmpeg_has_libass():
        raise SwaraError(
            "no_libass", "Video export needs ffmpeg with subtitle support (libass). Audio export still works."
        )
    fonts = get_settings().fonts_dir
    ass = dst.with_suffix(".ass")
    ass.write_text(ass_text, encoding="utf-8")
    vf = f"subtitles=filename='{ass.as_posix()}':fontsdir='{fonts.as_posix()}'"
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"color=c=0x1e1b4b:s=1280x720:r=24:d={duration:.2f}",
           "-i", str(audio_wav), "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k", "-shortest", "-movflags", "+faststart",
           "-f", "mp4", str(dst)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    ass.unlink(missing_ok=True)
    if proc.returncode != 0:
        raise SwaraError("encode_failed", f"Could not make the video: {proc.stderr[-300:]}")


@handler("karaoke")
def karaoke_job(ctx: JobContext) -> dict[str, Any]:
    assert ctx.song_id
    sid = ctx.song_id
    p = ctx.params
    fmt = p.get("format", "mp3")
    if fmt not in FORMATS:
        raise SwaraError("bad_format", f"Unknown export format {fmt}.")
    guide = float(p.get("guide", 0.0))
    if not 0 <= guide <= 0.3:
        raise SwaraError("bad_params", "Guide voice must be between 0 and 30%.")
    semis, cents, tempo = int(p.get("semitones", 0)), int(p.get("cents", 0)), float(p.get("tempo", 1.0))
    title = p.get("title") or "Karaoke"
    stem_path(sid, "instrumental")  # raises a friendly error if not separated yet

    key = {"semitones": semis, "cents": cents, "tempo": tempo, "guide": guide, "lufs": TARGET_LUFS,
           "lyrics": params_hash({"l": [(ln.text, ln.time) for ln in read_lyrics(sid)]}) if fmt == "mp4" else ""}
    dst = derived_path(sid, "karaoke", key, fmt)
    meta = derived_path(sid, "karaoke", key, "json")
    if dst.exists() and meta.exists():
        return {**json.loads(meta.read_text()), "file": str(dst.relative_to(song_dir(sid))), "format": fmt,
                "cached": True}

    stems = ["instrumental"] + (["vocals"] if guide > 0 else [])
    sub = JobContext(ctx.job_id, sid, {"semitones": semis, "cents": cents, "tempo": tempo, "stems": stems})
    sub.progress = ctx.sub(0, 70)  # type: ignore[method-assign,assignment]
    files = shift_job(sub)["files"]
    ctx.progress(72, "Mixing and balancing the volume…")
    inst, sr = io.read_audio(song_dir(sid) / files["instrumental"])
    voc = io.read_audio(song_dir(sid) / files["vocals"])[0] if guide > 0 else None
    y = mix_karaoke(inst, voc, guide, sr)
    lufs = io.integrated_lufs(y, sr)
    wav = derived_path(sid, "karaoke", key, "wav")
    with atomic_path(wav) as tmp:
        io.write_wav(tmp, y, sr)
    info = {"lufs": round(lufs, 1), "wav": str(wav.relative_to(song_dir(sid))), "duration": round(len(y) / sr, 2)}
    with atomic_path(meta) as tmp:
        tmp.write_text(json.dumps(info))
    ctx.progress(85, "Saving the file…")
    if fmt in ("mp3", "m4a"):
        with atomic_path(dst) as tmp:
            io.encode(wav, tmp, fmt, title=title)
    elif fmt == "mp4":
        ass = lyrics.to_ass(read_lyrics(sid), len(y) / sr, tempo=tempo, title=title)
        with atomic_path(dst) as tmp:
            render_mp4(wav, ass, tmp, len(y) / sr)
    return {**info, "file": str(dst.relative_to(song_dir(sid))), "format": fmt}
