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


def friendly(exc: BaseException) -> SwaraError:
    """Turn any exception into a SwaraError with a friendly message."""
    if isinstance(exc, SwaraError):
        return exc
    text = str(exc).lower()
    if isinstance(exc, MemoryError) or "out of memory" in text or "cuda error: out of memory" in text:
        return out_of_memory()
    return SwaraError("internal", f"Something went wrong: {exc}", 500)
