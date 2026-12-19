"""Background jobs: a Huey (SQLite) queue plus a `Job` table that holds status and progress.

The DB row is the single source of truth; Huey only carries the job id. Handlers are plain
functions registered with `@handler("kind")` that receive a JobContext and return a result dict.
"""

from __future__ import annotations

import logging
import os
import time
import traceback
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from huey import SqliteHuey
from sqlmodel import Session, select

from app.core.config import get_settings
from app.core.db import Job, get_engine, utcnow
from app.core.errors import friendly, not_found

log = logging.getLogger(__name__)

huey = SqliteHuey(
    "swarastudio",
    filename=str(get_settings().huey_path),
    immediate=os.environ.get("SWARA_HUEY_IMMEDIATE", "0") == "1",
)

Handler = Callable[["JobContext"], dict[str, Any]]
HANDLERS: dict[str, Handler] = {}


def handler(kind: str) -> Callable[[Handler], Handler]:
    """Register a job handler for `kind`."""

    def deco(fn: Handler) -> Handler:
        HANDLERS[kind] = fn
        return fn

    return deco


@dataclass
class JobContext:
    job_id: str
    song_id: str | None
    params: dict[str, Any]
    _last_write: float = 0.0

    def progress(self, pct: float, message: str = "") -> None:
        """Report progress 0–100. Writes are throttled to ~4/s except for the first/last."""
        now = time.monotonic()
        if now - self._last_write < 0.25 and 0 < pct < 100:
            return
        self._last_write = now
        _update(self.job_id, progress=max(0.0, min(100.0, pct)), message=message)

    def sub(self, start: float, end: float) -> Callable[[float, str], None]:
        """A progress callback mapping 0–100 onto [start, end] of this job."""

        def cb(p: float, m: str = "") -> None:
            self.progress(start + (end - start) * p / 100.0, m)

        return cb


def _update(job_id: str, **fields: Any) -> None:
    with Session(get_engine()) as s:
        job = s.get(Job, job_id)
        if job is None:
            return
        for k, v in fields.items():
            setattr(job, k, v)
        job.updated_at = utcnow()
        s.add(job)
        s.commit()


def create_job(kind: str, song_id: str | None, params: dict[str, Any]) -> Job:
    """Create a job and enqueue it, or return an identical job that is still queued/running."""
    if kind not in HANDLERS:
        raise ValueError(f"unknown job kind {kind}")
    with Session(get_engine()) as s:
        active = s.exec(
            select(Job).where(Job.kind == kind, Job.song_id == song_id, Job.status.in_(["queued", "running"]))  # type: ignore[attr-defined]
        ).all()
        for j in active:
            if j.params == params:
                return j
        job = Job(id=uuid.uuid4().hex, kind=kind, song_id=song_id, params=params)
        s.add(job)
        s.commit()
        s.refresh(job)
    run_job_task(job.id)
    with Session(get_engine()) as s:
        fresh = s.get(Job, job.id)
        assert fresh is not None
        return fresh


def get_job(job_id: str) -> Job:
    with Session(get_engine()) as s:
        job = s.get(Job, job_id)
        if job is None:
            raise not_found("job")
        return job


def run_job(job_id: str) -> None:
    """Execute a job synchronously (called by the Huey worker)."""
    job = get_job(job_id)
    fn = HANDLERS.get(job.kind)
    if fn is None:
        _update(job_id, status="failed", error_code="internal", error_message=f"Unknown job {job.kind}")
        return
    _update(job_id, status="running", progress=0.0, message="Starting…")
    ctx = JobContext(job_id=job_id, song_id=job.song_id, params=dict(job.params))
    try:
        result = fn(ctx)
        _update(job_id, status="done", progress=100.0, message="Done", result=result)
    except Exception as exc:  # noqa: BLE001 - every failure must reach the UI as a friendly message
        log.error("job %s failed: %s", job_id, traceback.format_exc())
        err = friendly(exc)
        _update(job_id, status="failed", error_code=err.code, error_message=err.message)


@huey.task()
def run_job_task(job_id: str) -> None:
    run_job(job_id)
