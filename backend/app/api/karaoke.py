"""Karaoke export and lyrics (LRC) endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from app.api.deps import job_out, load_song
from app.audio import karaoke, lyrics
from app.audio.analysis import stem_path
from app.core.jobs import create_job
from app.schemas.common import JobOut

router = APIRouter(prefix="/api/songs/{song_id}", tags=["karaoke"])


class KaraokeRequest(BaseModel):
    semitones: int = Field(0, ge=-12, le=12)
    cents: int = Field(0, ge=-50, le=50)
    tempo: float = Field(1.0, ge=0.5, le=1.2)
    guide: float = Field(0.0, ge=0.0, le=0.3)
    format: str = Field("mp3", pattern="^(mp3|wav|m4a|mp4)$")


@router.post("/karaoke", response_model=JobOut)
def make_karaoke(song_id: str, req: KaraokeRequest) -> JobOut:
    song = load_song(song_id)
    stem_path(song_id, "instrumental")
    return job_out(create_job("karaoke", song_id, {**req.model_dump(), "title": song.title}))


@router.get("/karaoke/capabilities")
def capabilities(song_id: str) -> dict[str, Any]:
    return {"formats": ["mp3", "wav", "m4a"] + (["mp4"] if karaoke.ffmpeg_has_libass() else [])}


class LyricLineIn(BaseModel):
    text: str
    time: float | None = None


class LyricsIn(BaseModel):
    text: str | None = None  # pasted lyrics (replaces lines, keeps times of unchanged lines)
    lines: list[LyricLineIn] | None = None  # or the full synced list


@router.get("/lyrics")
def get_lyrics(song_id: str) -> dict[str, Any]:
    load_song(song_id)
    return {"lines": [{"text": ln.text, "time": ln.time} for ln in karaoke.read_lyrics(song_id)]}


@router.put("/lyrics")
def put_lyrics(song_id: str, body: LyricsIn) -> dict[str, Any]:
    load_song(song_id)
    if body.lines is not None:
        lines = [lyrics.LyricLine(ln.text.strip(), ln.time) for ln in body.lines if ln.text.strip()]
    else:
        old = {ln.text: ln.time for ln in karaoke.read_lyrics(song_id)}
        lines = [lyrics.LyricLine(t, old.get(t)) for t in lyrics.split_lines(body.text or "")]
    karaoke.write_lyrics(song_id, lines)
    return get_lyrics(song_id)


@router.get("/lyrics.lrc", response_class=PlainTextResponse)
def lrc(song_id: str, tempo: float = 1.0) -> PlainTextResponse:
    song = load_song(song_id)
    text = lyrics.to_lrc(karaoke.read_lyrics(song_id), song.title, tempo)
    return PlainTextResponse(text, headers={"Content-Disposition": f'attachment; filename="{song.id}.lrc"'})
