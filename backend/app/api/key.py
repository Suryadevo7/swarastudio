"""Key / shruti endpoints: analysis, manual Sa, shruti matching, key and tempo change."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlmodel import Session

from app.api.deps import job_out, load_song
from app.audio import analysis, pitch_shift
from app.core.db import Setting, get_engine
from app.core.errors import SwaraError
from app.core.jobs import create_job
from app.schemas.common import JobOut
from app.transcription import pitch

router = APIRouter(tags=["key"])


@router.get("/api/songs/{song_id}/analysis")
def get_analysis(song_id: str) -> dict[str, Any]:
    load_song(song_id)
    return {"analysis": analysis.read_analysis(song_id), "sa_hz": analysis.current_sa(song_id),
            "has_vocals": analysis.has_stem(song_id, "vocals")}


@router.post("/api/songs/{song_id}/analyze", response_model=JobOut)
def analyze(song_id: str) -> JobOut:
    load_song(song_id)
    return job_out(create_job("analyze", song_id, {"vocals": analysis.has_stem(song_id, "vocals")}))


class SaChoice(BaseModel):
    sa_hz: float | None = Field(default=None, gt=50, lt=1000)
    pitch_class: str | None = None  # e.g. "5" (kattai), "White 5", "G"
    cents: float = Field(default=0.0, ge=-50, le=50)
    octave: int = 3


def resolve_sa(c: SaChoice) -> float | None:
    if c.sa_hz is not None:
        return c.sa_hz
    if c.pitch_class is None:
        return None
    try:
        pc = pitch.parse_pitch_class(c.pitch_class)
    except ValueError as exc:
        raise SwaraError("bad_sa", str(exc)) from exc
    return pitch.midi_to_hz(12 * (c.octave + 1) + pc + c.cents / 100.0)


@router.put("/api/songs/{song_id}/sa")
def set_sa(song_id: str, choice: SaChoice) -> dict[str, Any]:
    """Manually set (or clear, with an empty body) the song's Sa."""
    load_song(song_id)
    analysis.set_manual_sa(song_id, resolve_sa(choice))
    return get_analysis(song_id)


@router.get("/api/shruti/tables")
def tables() -> dict[str, Any]:
    return {"western": pitch.NOTE_NAMES, "kattai": pitch.KATTAI, "hindustani": pitch.HINDUSTANI}


@router.get("/api/shruti/describe")
def describe(hz: float) -> dict[str, Any]:
    return asdict(pitch.describe_sa(hz))


@router.get("/api/shruti/match")
def match(song_sa_hz: float, user_sa: str, user_cents: float = 0.0) -> dict[str, Any]:
    """Shifts that put the song's Sa on the user's Sa, nearest first."""
    try:
        pc = pitch.parse_pitch_class(user_sa)
    except ValueError as exc:
        raise SwaraError("bad_sa", str(exc)) from exc
    return {"options": [asdict(s) for s in pitch.shruti_match(song_sa_hz, pc, user_cents)]}


class ShiftRequest(BaseModel):
    semitones: int = Field(0, ge=-12, le=12)
    cents: int = Field(0, ge=-50, le=50)
    tempo: float = Field(1.0, ge=0.5, le=1.2)
    stems: list[str] = ["mix"]


@router.post("/api/songs/{song_id}/shift", response_model=JobOut)
def shift(song_id: str, req: ShiftRequest) -> JobOut:
    load_song(song_id)
    for s in req.stems:
        analysis.stem_path(song_id, s)  # friendly error if stems are missing
    return job_out(create_job("shift", song_id, req.model_dump()))


@router.get("/api/pitch/engines")
def engines() -> dict[str, list[str]]:
    return {"engines": pitch_shift.available_engines()}


@router.get("/api/settings/{key}")
def get_setting(key: str) -> dict[str, Any]:
    with Session(get_engine()) as s:
        row = s.get(Setting, key)
        return row.value if row else {}


@router.put("/api/settings/{key}")
def put_setting(key: str, value: dict[str, Any]) -> dict[str, Any]:
    with Session(get_engine()) as s:
        row = s.get(Setting, key) or Setting(key=key)
        row.value = value
        s.add(row)
        s.commit()
        return value
