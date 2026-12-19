"""Content-addressed file layout and the derived-file cache.

Every derived file's path is a pure function of (song id, step, params), so repeating a request
returns the cached file instantly. Writes go through `atomic_path` so a crash never leaves a
half-written file in the cache.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from app.core.config import get_settings


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()


def params_hash(params: dict[str, Any]) -> str:
    """Short stable hash of a params dict (key order independent)."""
    blob = json.dumps(params, sort_keys=True, default=str).encode()
    return hashlib.sha256(blob).hexdigest()[:12]


def song_dir(song_id: str) -> Path:
    return get_settings().outputs_dir / song_id


def upload_dir(song_id: str) -> Path:
    return get_settings().uploads_dir / song_id


def source_wav(song_id: str) -> Path:
    return song_dir(song_id) / "source.wav"


def peaks_json(song_id: str) -> Path:
    return song_dir(song_id) / "peaks.json"


def stems_dir(song_id: str, model: str) -> Path:
    return song_dir(song_id) / "stems" / safe_name(model)


def shifted_path(song_id: str, stem: str, semitones: int, cents: int, tempo: float = 1.0) -> Path:
    tag = f"{semitones:+d}_{cents:+d}" + ("" if abs(tempo - 1.0) < 1e-6 else f"_t{tempo:.2f}")
    return song_dir(song_id) / "shifted" / safe_name(stem) / f"{tag}.wav"


def derived_path(song_id: str, step: str, params: dict[str, Any], ext: str) -> Path:
    """Generic cache path: outputs/<song>/<step>/<paramhash>.<ext>."""
    return song_dir(song_id) / step / f"{params_hash(params)}.{ext}"


def safe_name(name: str) -> str:
    keep = "".join(c if c.isalnum() or c in "-_." else "_" for c in name)
    return keep.strip(".") or "x"


@contextmanager
def atomic_path(final: Path) -> Iterator[Path]:
    """Yield a temp path next to `final`; rename it into place only if the block succeeds."""
    final.parent.mkdir(parents=True, exist_ok=True)
    tmp = final.with_name(f".tmp-{os.getpid()}-{uuid.uuid4().hex[:8]}-{final.name}")
    try:
        yield tmp
        os.replace(tmp, final)
    finally:
        if tmp.exists():
            tmp.unlink()


def delete_song_files(song_id: str) -> None:
    for d in (song_dir(song_id), upload_dir(song_id)):
        shutil.rmtree(d, ignore_errors=True)
