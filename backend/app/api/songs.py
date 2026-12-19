"""Library: upload, list, delete, and serve song files."""

from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path

from fastapi import APIRouter, File, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.api.deps import load_song, song_out
from app.audio import io
from app.core.config import get_settings
from app.core.db import Job, Song, get_engine
from app.core.errors import SwaraError, not_found, unsupported_file
from app.core.storage import atomic_path, delete_song_files, peaks_json, sha256_file, song_dir, source_wav, upload_dir
from app.schemas.common import SongOut

router = APIRouter(prefix="/api/songs", tags=["songs"])


@router.post("", response_model=SongOut)
def upload_song(file: UploadFile = File(...)) -> SongOut:
    """Save an uploaded file, convert it to 44.1 kHz stereo WAV and add it to the library."""
    name = Path(file.filename or "song").name
    ext = Path(name).suffix.lower()
    if ext not in io.UPLOAD_EXTS:
        raise unsupported_file(name)
    s = get_settings()
    tmp = s.uploads_dir / f".incoming-{uuid.uuid4().hex}{ext}"
    limit = s.max_upload_mb * 1_000_000
    size = 0
    with open(tmp, "wb") as out:
        while chunk := file.file.read(1 << 20):
            size += len(chunk)
            if size > limit:
                out.close()
                tmp.unlink(missing_ok=True)
                raise SwaraError("too_large", f"That file is bigger than {s.max_upload_mb} MB.", 413)
            out.write(chunk)
    try:
        song_id = sha256_file(tmp)[:16]
        with Session(get_engine()) as db:
            existing = db.get(Song, song_id)
            if existing is not None:
                return song_out(existing)
        duration = io.probe_duration(tmp)
        udir = upload_dir(song_id)
        udir.mkdir(parents=True, exist_ok=True)
        original = udir / f"original{ext}"
        shutil.move(str(tmp), original)
        try:
            with atomic_path(source_wav(song_id)) as wav_tmp:
                io.decode_to_wav(original, wav_tmp)
            y, _ = io.read_audio(source_wav(song_id))
            with atomic_path(peaks_json(song_id)) as peaks_tmp:
                peaks_tmp.write_text(json.dumps(io.compute_peaks(y)))
        except Exception:
            delete_song_files(song_id)
            raise
        song = Song(id=song_id, title=Path(name).stem, filename=name, ext=ext, duration=duration)
        with Session(get_engine()) as db:
            db.add(song)
            try:
                db.commit()
            except IntegrityError:  # the same file was uploaded twice at the same moment
                db.rollback()
                return song_out(load_song(song_id))
            db.refresh(song)
            return song_out(song)
    finally:
        tmp.unlink(missing_ok=True)


@router.get("", response_model=list[SongOut])
def list_songs() -> list[SongOut]:
    with Session(get_engine()) as db:
        songs = db.exec(select(Song).order_by(Song.created_at.desc())).all()  # type: ignore[attr-defined]
        return [song_out(x) for x in songs]


@router.get("/{song_id}", response_model=SongOut)
def get_song(song_id: str) -> SongOut:
    return song_out(load_song(song_id))


@router.patch("/{song_id}", response_model=SongOut)
def rename_song(song_id: str, body: dict[str, str]) -> SongOut:
    with Session(get_engine()) as db:
        song = db.get(Song, song_id)
        if song is None:
            raise not_found()
        song.title = body.get("title", song.title).strip() or song.title
        db.add(song)
        db.commit()
        db.refresh(song)
        return song_out(song)


@router.delete("/{song_id}")
def delete_song(song_id: str) -> dict[str, bool]:
    with Session(get_engine()) as db:
        song = db.get(Song, song_id)
        if song is None:
            raise not_found()
        for job in db.exec(select(Job).where(Job.song_id == song_id)).all():
            db.delete(job)
        db.delete(song)
        db.commit()
    delete_song_files(song_id)
    return {"ok": True}


@router.get("/{song_id}/peaks")
def get_peaks(song_id: str) -> JSONResponse:
    load_song(song_id)
    return JSONResponse(json.loads(peaks_json(song_id).read_text()))


@router.get("/{song_id}/audio")
def get_audio(song_id: str) -> FileResponse:
    load_song(song_id)
    return FileResponse(source_wav(song_id), media_type="audio/wav")


@router.get("/{song_id}/files/{rel:path}")
def get_file(song_id: str, rel: str, download: bool = False) -> FileResponse:
    """Serve any derived file of a song (stems, exports…), refusing paths outside its folder."""
    song = load_song(song_id)
    base = song_dir(song_id).resolve()
    path = (base / rel).resolve()
    if base not in path.parents or not path.is_file():
        raise not_found("file")
    filename = f"{song.title} - {path.parent.name}-{path.name}" if download else None
    return FileResponse(path, filename=filename)
