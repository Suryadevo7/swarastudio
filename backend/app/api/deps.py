"""Shared API helpers."""

from __future__ import annotations

from sqlmodel import Session

from app.core.db import Job, Song, get_engine
from app.core.errors import not_found
from app.schemas.common import JobOut, SongOut


def load_song(song_id: str) -> Song:
    with Session(get_engine()) as s:
        song = s.get(Song, song_id)
        if song is None:
            raise not_found("song")
        return song


def song_out(song: Song) -> SongOut:
    return SongOut(
        id=song.id, title=song.title, filename=song.filename, duration=song.duration,
        created_at=song.created_at, audio_url=f"/api/songs/{song.id}/audio",
        peaks_url=f"/api/songs/{song.id}/peaks",
    )


def job_out(job: Job) -> JobOut:
    return JobOut.model_validate(job, from_attributes=True)
