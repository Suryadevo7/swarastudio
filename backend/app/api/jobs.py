"""Job status: polling and Server-Sent Events."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from sqlmodel import Session, select

from app.api.deps import job_out
from app.core.db import Job, get_engine
from app.core.jobs import get_job
from app.schemas.common import JobOut

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


@router.get("/{job_id}", response_model=JobOut)
def read_job(job_id: str) -> JobOut:
    return job_out(get_job(job_id))


@router.get("", response_model=list[JobOut])
def list_jobs(song_id: str | None = None, active: bool = False) -> list[JobOut]:
    with Session(get_engine()) as s:
        q = select(Job).order_by(Job.created_at.desc()).limit(100)  # type: ignore[attr-defined]
        if song_id:
            q = q.where(Job.song_id == song_id)
        if active:
            q = q.where(Job.status.in_(["queued", "running"]))  # type: ignore[attr-defined]
        return [job_out(j) for j in s.exec(q).all()]


@router.get("/{job_id}/events")
async def job_events(job_id: str) -> StreamingResponse:
    """Stream job updates as SSE until the job finishes."""
    get_job(job_id)

    async def gen() -> AsyncIterator[str]:
        last = ""
        while True:
            job = job_out(get_job(job_id))
            payload = job.model_dump_json()
            if payload != last:
                last = payload
                yield f"data: {payload}\n\n"
            if job.status in ("done", "failed"):
                break
            await asyncio.sleep(0.5)
        yield "event: end\ndata: {}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


__all__ = ["router", "json"]
