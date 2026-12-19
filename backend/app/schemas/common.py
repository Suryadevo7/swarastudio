"""API response/request models (Pydantic v2)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel


class SongOut(BaseModel):
    id: str
    title: str
    filename: str
    duration: float
    created_at: datetime
    audio_url: str
    peaks_url: str


class JobOut(BaseModel):
    id: str
    kind: str
    song_id: str | None
    params: dict[str, Any]
    status: str
    progress: float
    message: str
    result: dict[str, Any] | None
    error_code: str | None
    error_message: str | None


class ModelInfo(BaseModel):
    name: str
    label: str
    purpose: str
    size_mb: int
    downloaded: bool


class SystemInfo(BaseModel):
    version: str
    device: str
    tools: dict[str, bool]
    fake_models: bool
    lan_urls: list[str]
    models_ready: bool
