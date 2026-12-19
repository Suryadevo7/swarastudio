"""Huey entry point: imports every module that registers job handlers.

Run the worker with:  huey_consumer app.tasks.huey -w 1 -k thread
"""

from app.audio import analysis, karaoke, models, separation  # noqa: F401
from app.core.jobs import huey
from app.transcription import sheet_job, swara_job  # noqa: F401

__all__ = ["huey"]
