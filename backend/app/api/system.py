"""System info and first-run model management."""

from __future__ import annotations

import socket

from fastapi import APIRouter
from pydantic import BaseModel

from app import __version__
from app.api.deps import job_out
from app.audio import models
from app.core.config import get_device, get_settings, tool_status
from app.core.jobs import create_job
from app.schemas.common import JobOut, ModelInfo, SystemInfo

router = APIRouter(prefix="/api", tags=["system"])


def lan_ips() -> list[str]:
    """Best-effort list of this machine's LAN IPv4 addresses."""
    ips: set[str] = set()
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("10.255.255.255", 1))
            ips.add(sock.getsockname()[0])
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(str(info[4][0]))
    except OSError:
        pass
    return sorted(ip for ip in ips if not ip.startswith("127."))


@router.get("/system", response_model=SystemInfo)
def system_info() -> SystemInfo:
    st = models.status()
    return SystemInfo(
        version=__version__, device=get_device(), tools=tool_status(),
        fake_models=get_settings().fake_models,
        lan_urls=[f"http://{ip}:8000" for ip in lan_ips()],
        models_ready=any(m["downloaded"] for m in st if m["purpose"] in ("2stem", "2stem_fast")),
    )


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/models", response_model=list[ModelInfo])
def list_models() -> list[ModelInfo]:
    return [ModelInfo(**m) for m in models.status()]


class DownloadRequest(BaseModel):
    models: list[str] = []


@router.post("/models/download", response_model=JobOut)
def download(req: DownloadRequest) -> JobOut:
    return job_out(create_job("download_models", None, {"models": sorted(req.models)}))
