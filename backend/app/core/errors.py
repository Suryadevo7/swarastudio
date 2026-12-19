"""Friendly, user-facing errors. Every message must be understandable by a non-technical user."""

from __future__ import annotations


class SwaraError(Exception):
    """An error with a stable code and a plain-language message for the UI."""

    def __init__(self, code: str, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def unsupported_file(name: str) -> SwaraError:
    return SwaraError(
        "unsupported_file",
        f"Sorry, “{name}” isn't a song file we can open. Please choose an MP3, WAV, M4A, FLAC or OGG file.",
        415,
    )


def not_found(what: str = "song") -> SwaraError:
    return SwaraError("not_found", f"We couldn't find that {what}. It may have been deleted.", 404)


def out_of_memory() -> SwaraError:
    return SwaraError(
        "out_of_memory",
        "The computer ran out of memory on this song. Try the “Fast” option, or close other programs and try again.",
        507,
    )


def model_missing(model: str) -> SwaraError:
    return SwaraError(
        "model_missing",
        f"The sound model “{model}” isn't downloaded yet. Open the Models page and press Download.",
        409,
    )


def download_failed(detail: str) -> SwaraError:
    return SwaraError(
        "download_failed",
        "Downloading the models failed. Please check the internet connection and press Try again. "
        f"({detail})",
        502,
    )


def disk_full() -> SwaraError:
    return SwaraError(
        "disk_full",
        "The computer's disk is full. Delete some songs you no longer need (or free up space) and try again.",
        507,
    )


def tool_missing(tool: str) -> SwaraError:
    return SwaraError(
        "tool_missing",
        f"A helper program ({tool}) is missing on this computer. Please run the setup again (see the README).",
        500,
    )


def took_too_long() -> SwaraError:
    return SwaraError("took_too_long", "This took far too long and was stopped. Please try again, or try a shorter "
                      "song or the “Fast”/“Quick draft” options.", 504)


def busy() -> SwaraError:
    return SwaraError("busy", "SwaraStudio is busy saving something. Please try again in a moment.", 503)


def no_permission() -> SwaraError:
    return SwaraError("no_permission", "SwaraStudio isn't allowed to save files in its data folder. Please check the "
                      "folder's permissions (see the README).", 500)


_NETWORK_HINTS = ("name resolution", "connection refused", "connection reset", "network is unreachable",
                  "timed out", "max retries exceeded", "failed to establish", "urlopen error", "ssl")
_TOOLS = ("ffmpeg", "ffprobe", "rubberband", "mscore", "musescore")


def friendly(exc: BaseException) -> SwaraError:
    """Turn any exception into a SwaraError with a friendly message and, where possible, a next step."""
    import errno
    import subprocess
    import urllib.error

    if isinstance(exc, SwaraError):
        return exc
    text = str(exc).lower()
    if isinstance(exc, MemoryError) or any(s in text for s in ("out of memory", "cannot allocate memory",
                                                                "bad_alloc", "not enough memory")):
        return out_of_memory()
    if (isinstance(exc, OSError) and exc.errno == errno.ENOSPC) or "no space left" in text:
        return disk_full()
    if isinstance(exc, subprocess.TimeoutExpired):
        return took_too_long()
    if isinstance(exc, FileNotFoundError):
        name = str(exc.filename or "").lower()
        for tool in _TOOLS:
            if tool in name or f"'{tool}'" in text:
                return tool_missing(tool)
    if isinstance(exc, PermissionError):
        return no_permission()
    network = isinstance(exc, (urllib.error.URLError, ConnectionError, TimeoutError))
    if network or any(h in text for h in _NETWORK_HINTS):
        return download_failed(type(exc).__name__)
    if "database is locked" in text:
        return busy()
    detail = f"{type(exc).__name__}: {str(exc)[:160]}"
    return SwaraError("internal", "Something went wrong while working on this. Please try again; if it keeps "
                      f"happening, restart SwaraStudio. (Details for a helper: {detail})", 500)
