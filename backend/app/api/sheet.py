"""Western sheet music endpoints."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.api.deps import job_out, load_song
from app.audio.analysis import stem_path
from app.core.jobs import create_job
from app.schemas.common import JobOut

router = APIRouter(prefix="/api/songs/{song_id}", tags=["sheet"])


class SheetRequest(BaseModel):
    mode: str = Field("melody", pattern="^(melody|accompaniment)$")
    grid: int = Field(16)
    time_sig: str = Field("4/4", pattern="^(4/4|3/4|2/4|6/8)$")
    method: str = Field("crepe", pattern="^(crepe|basic-pitch)$")
    transpose: int = Field(0, ge=-12, le=12)
    model: str | None = Field(None, pattern="^(full|tiny)$")
    stem: str | None = None


@router.post("/sheet", response_model=JobOut)
def make_sheet(song_id: str, req: SheetRequest) -> JobOut:
    load_song(song_id)
    stem_path(song_id, req.stem or ("vocals" if req.mode == "melody" else "instrumental"))
    return job_out(create_job("western", song_id, req.model_dump()))
