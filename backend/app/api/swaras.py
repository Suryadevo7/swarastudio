"""Swara (Indian notation) endpoints: theory tables, transcription jobs, notation, corrections, exports."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.api.deps import job_out, load_song
from app.core.errors import SwaraError
from app.core.jobs import create_job
from app.schemas.common import JobOut
from app.transcription import notation, ragas, swara, swara_job

router = APIRouter(tags=["swaras"])


@router.get("/api/swara/meta")
def meta() -> dict[str, Any]:
    """Everything the UI needs to offer ragas, talas and scripts."""
    return {
        "melakartas": [s.to_dict() for s in ragas.MELAKARTAS],
        "thaats": [s.to_dict() for s in ragas.THAAT_SCALES],
        "ragas": [s.to_dict() for s in ragas.COMMON_RAGAS],
        "talas": [t.to_dict() for t in notation.TALAS.values()],
        "scripts": [{"key": k, "label": swara.SCRIPT_LABELS[k]} for k in swara.SCRIPTS],
    }


class ParseRequest(BaseModel):
    text: str = Field(max_length=500)


@router.post("/api/swara/parse")
def parse(req: ParseRequest) -> dict[str, Any]:
    """Check a custom raga ('arohanam / avarohanam') and return its notes."""
    try:
        sc = ragas.custom_scale(req.text)
    except ValueError as e:
        raise SwaraError("bad_raga", f"{e}.") from None
    return sc.to_dict()


class SwaraRequest(BaseModel):
    scale: str = "all"
    custom: str | None = Field(None, max_length=500)
    mode: str = Field("simple", pattern="^(simple|detailed)$")
    model: str | None = Field(None, pattern="^(full|tiny)$")
    stem: str = "vocals"
    tolerance: float = Field(40.0, ge=15, le=60)


@router.post("/api/songs/{song_id}/swaras", response_model=JobOut)
def make_swaras(song_id: str, req: SwaraRequest) -> JobOut:
    load_song(song_id)
    swara_job._scale(req.scale, req.custom)  # validate before queueing
    return job_out(create_job("swara", song_id, req.model_dump()))


class NotationQuery(BaseModel):
    tradition: str = "carnatic"
    script: str = "latin"
    tala: str = "adi"
    subdiv: int = 2
    sam_shift: int = Field(0, ge=-64, le=64)
    numbers: bool = True


def _opts(tradition: str, script: str, tala: str, subdiv: int, sam_shift: int, numbers: bool) -> dict[str, Any]:
    return NotationQuery(tradition=tradition, script=script, tala=tala, subdiv=subdiv, sam_shift=sam_shift,
                         numbers=numbers).model_dump()


@router.get("/api/songs/{song_id}/swaras/{run}")
def get_notation(song_id: str, run: str, tradition: str = "carnatic", script: str = "latin", tala: str = "adi",
                 subdiv: int = 2, sam_shift: int = 0, numbers: bool = True) -> dict[str, Any]:
    load_song(song_id)
    return swara_job.build_notation(song_id, run, **_opts(tradition, script, tala, subdiv, sam_shift, numbers))


@router.get("/api/songs/{song_id}/swaras/{run}/contour")
def get_contour(song_id: str, run: str) -> FileResponse:
    load_song(song_id)
    p = swara_job.run_dir(song_id, run) / "contour.json"
    if not p.exists():
        raise SwaraError("not_found", "That swara transcription was not found.", 404)
    return FileResponse(p, media_type="application/json")


class NoteIn(BaseModel):
    start: float = Field(ge=0)
    end: float = Field(ge=0)
    semitone: int = Field(ge=-36, le=36)
    cents_mean: float = 0.0
    short: bool = False
    ornament: str | None = Field(None, pattern="^(meend|gamaka)$")
    stable_end: float | None = None


class EditsIn(BaseModel):
    notes: list[NoteIn] = Field(max_length=20000)


@router.put("/api/songs/{song_id}/swaras/{run}/notes")
def put_notes(song_id: str, run: str, body: EditsIn) -> dict[str, Any]:
    """Save the user's corrected notes."""
    load_song(song_id)
    data = swara_job.save_edits(song_id, run, [n.model_dump() for n in body.notes])
    return {"edited": data["edited"], "notes": len(data["notes"])}


@router.delete("/api/songs/{song_id}/swaras/{run}/notes")
def reset_notes(song_id: str, run: str) -> dict[str, Any]:
    """Undo all corrections."""
    load_song(song_id)
    data = swara_job.save_edits(song_id, run, None)
    return {"edited": data["edited"], "notes": len(data["notes"])}


@router.get("/api/songs/{song_id}/swaras/{run}/export.{fmt}")
def export(song_id: str, run: str, fmt: str, tradition: str = "carnatic", script: str = "latin", tala: str = "adi",
           subdiv: int = 2, sam_shift: int = 0, numbers: bool = True) -> FileResponse:
    song = load_song(song_id)
    path = swara_job.export(song_id, run, fmt, song.title,
                            **_opts(tradition, script, tala, subdiv, sam_shift, numbers))
    return FileResponse(path, media_type=swara_job.EXPORTS[fmt], filename=f"{song.title} - swaras.{fmt}")
