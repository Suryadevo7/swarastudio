"""Model registry and first-run model download (separation models + PDF fonts)."""

from __future__ import annotations

import threading
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.core.errors import download_failed
from app.core.jobs import JobContext, handler


@dataclass(frozen=True)
class ModelSpec:
    name: str
    label: str
    purpose: str  # "2stem" | "2stem_fast" | "4stem"
    size_mb: int  # approximate download size, for progress and the UI


def registry() -> list[ModelSpec]:
    s = get_settings()
    return [
        ModelSpec(s.model_2stem, "Best voice remover (Mel-Band RoFormer)", "2stem", 913),
        ModelSpec(s.model_2stem_fast, "Fast voice remover (MDX-Net)", "2stem_fast", 67),
        ModelSpec(s.model_4stem, "4-part splitter: voice, drums, bass, other (Demucs)", "4stem", 337),
    ]


FONT_BASE = "https://raw.githubusercontent.com/notofonts/notofonts.github.io/main/fonts"
FONTS = ["NotoSans", "NotoSansDevanagari", "NotoSansMalayalam", "NotoSansTamil", "NotoSansKannada",
         "NotoSansTelugu"]


def marker(name: str) -> Path:
    return get_settings().models_dir / f".ok-{name}"


def is_downloaded(name: str) -> bool:
    if get_settings().fake_models:
        return True
    return marker(name).exists()


def fonts_ready() -> bool:
    d = get_settings().fonts_dir
    return all((d / f"{f}-Regular.ttf").exists() for f in FONTS)


def status() -> list[dict[str, Any]]:
    return [
        {"name": m.name, "label": m.label, "purpose": m.purpose, "size_mb": m.size_mb,
         "downloaded": is_downloaded(m.name)}
        for m in registry()
    ]


def _dir_size(d: Path) -> int:
    return sum(p.stat().st_size for p in d.rglob("*") if p.is_file())


def download_model(name: str, on_bytes: Any = None) -> None:
    """Download one separation model via audio-separator, then write the ready marker."""
    from audio_separator.separator import Separator

    s = get_settings()
    sep = Separator(model_file_dir=str(s.models_dir), output_dir=str(s.models_dir / "_tmp"), info_only=False)
    sep.download_model_files(name)
    marker(name).write_text("ok")


def download_fonts() -> None:
    d = get_settings().fonts_dir
    d.mkdir(parents=True, exist_ok=True)
    for f in FONTS:
        dst = d / f"{f}-Regular.ttf"
        if dst.exists():
            continue
        url = f"{FONT_BASE}/{f}/hinted/ttf/{f}-Regular.ttf"
        tmp = dst.with_suffix(".part")
        urllib.request.urlretrieve(url, tmp)
        tmp.rename(dst)


@handler("download_models")
def download_models_job(ctx: JobContext) -> dict[str, Any]:
    """Download the requested models (default: all missing) with byte-based progress."""
    wanted = ctx.params.get("models") or [m.name for m in registry() if not is_downloaded(m.name)]
    specs = [m for m in registry() if m.name in wanted]
    total = max(1, sum(m.size_mb for m in specs)) * 1_000_000
    s = get_settings()
    done_bytes = 0
    for m in specs:
        ctx.progress(100 * done_bytes / total, f"Downloading {m.label}…")
        start = _dir_size(s.models_dir)
        stop = threading.Event()

        def watch(
            base: int = done_bytes, start: int = start, label: str = m.label, stop: threading.Event = stop
        ) -> None:
            while not stop.wait(1.0):
                got = _dir_size(s.models_dir) - start
                ctx.progress(min(99.0, 100 * (base + got) / total), f"Downloading {label}… {got // 1_000_000} MB")

        t = threading.Thread(target=watch, daemon=True)
        t.start()
        try:
            download_model(m.name)
        except Exception as exc:  # network errors, HTTP 404, disk full
            raise download_failed(str(exc)[:200]) from exc
        finally:
            stop.set()
            t.join()
        done_bytes += m.size_mb * 1_000_000
    ctx.progress(99, "Downloading fonts for printing…")
    try:
        download_fonts()
    except Exception as exc:
        raise download_failed(f"fonts: {exc}") from exc
    time.sleep(0)
    return {"models": [m.name for m in specs]}
