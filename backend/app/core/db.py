"""SQLite database (SQLModel): songs, jobs, user edits."""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, Column
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError
from sqlmodel import Field, Session, SQLModel, create_engine

from app.core.config import get_settings


def utcnow() -> datetime:
    return datetime.now(UTC)


class Song(SQLModel, table=True):
    id: str = Field(primary_key=True)  # first 16 hex chars of sha256 of the original file
    title: str
    filename: str
    ext: str
    duration: float
    created_at: datetime = Field(default_factory=utcnow)


class Job(SQLModel, table=True):
    id: str = Field(primary_key=True)
    kind: str = Field(index=True)
    song_id: str | None = Field(default=None, index=True)
    params: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    status: str = Field(default="queued", index=True)  # queued | running | done | failed
    progress: float = 0.0
    message: str = ""
    result: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON))
    error_code: str | None = None
    error_message: str | None = None
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class Setting(SQLModel, table=True):
    """Small key/value store for user preferences (e.g. default Sa, script)."""

    key: str = Field(primary_key=True)
    value: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))


_engine: Engine | None = None
_engine_lock = threading.Lock()


def get_engine() -> Engine:
    """Create the engine and tables once (thread-safe; tolerates the API and worker racing)."""
    global _engine
    if _engine is not None:
        return _engine
    with _engine_lock:
        if _engine is None:
            s = get_settings()
            engine = create_engine(f"sqlite:///{s.db_path}", connect_args={"check_same_thread": False, "timeout": 30})
            with engine.connect() as conn:
                conn.exec_driver_sql("PRAGMA journal_mode=WAL")
            for attempt in range(5):
                try:
                    SQLModel.metadata.create_all(engine)
                    break
                except OperationalError as exc:  # another process created a table at the same moment
                    if "already exists" not in str(exc) or attempt == 4:
                        raise
                    time.sleep(0.2)
            _engine = engine
    return _engine


def get_session() -> Iterator[Session]:
    with Session(get_engine()) as session:
        yield session
