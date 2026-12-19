"""FastAPI application: API routes, friendly errors, and (in serve mode) the built frontend."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from app import __version__, tasks  # noqa: F401  (registers job handlers)
from app.api import jobs, karaoke, key, sheet, songs, stems, swaras, system
from app.core.config import REPO_ROOT, get_settings
from app.core.db import get_engine
from app.core.errors import SwaraError, friendly

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="SwaraStudio", version=__version__)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(SwaraError)
async def swara_error(_: Request, exc: SwaraError) -> JSONResponse:
    return JSONResponse({"error": exc.code, "message": exc.message}, status_code=exc.status)


@app.exception_handler(Exception)
async def any_error(_: Request, exc: Exception) -> JSONResponse:
    err = friendly(exc)
    return JSONResponse({"error": err.code, "message": err.message}, status_code=err.status)


for r in (system.router, songs.router, jobs.router, stems.router, key.router, karaoke.router, sheet.router,
          swaras.router):
    app.include_router(r)

get_settings()  # create data dirs
get_engine()  # create tables before serving requests

DIST = REPO_ROOT / "frontend" / "dist"
if DIST.exists():

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        """Serve the built frontend (single-page app) for any non-API path."""
        target = (DIST / path).resolve()
        if path and DIST.resolve() in target.parents and target.is_file():
            return FileResponse(target)
        return FileResponse(DIST / "index.html")
