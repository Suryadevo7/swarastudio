"""Stem separation endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel

from app.api.deps import job_out, load_song
from app.audio import separation
from app.core.config import get_device
from app.core.jobs import create_job
from app.schemas.common import JobOut

router = APIRouter(prefix="/api/songs/{song_id}", tags=["stems"])

# Measured seconds of processing per second of audio (see CLAUDE.md). GPU numbers are rough guesses.
RTF = {"cpu": {"2stem": 2.8, "2stem_fast": 0.9, "4stem": 4.0},
       "mps": {"2stem": 0.6, "2stem_fast": 0.25, "4stem": 1.0},
       "cuda": {"2stem": 0.15, "2stem_fast": 0.08, "4stem": 0.3}}


class SeparateRequest(BaseModel):
    mode: str = "2stem"


@router.get("/stems")
def get_stems(song_id: str) -> dict[str, Any]:
    song = load_song(song_id)
    device = get_device()
    rtf = RTF.get(device, RTF["cpu"])
    return {
        "separations": separation.list_separations(song_id),
        "estimates": {m: round(song.duration * rtf[m] + 10) for m in separation.MODES},
        "device": device,
    }


@router.post("/separate", response_model=JobOut)
def separate(song_id: str, req: SeparateRequest) -> JobOut:
    load_song(song_id)
    separation.model_for(req.mode)  # validates the mode
    return job_out(create_job("separate", song_id, {"mode": req.mode}))
