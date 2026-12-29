"""Reading input files with clear, user-facing errors."""

import hashlib
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from noteninja.errors import InputError


def read_file(path: Path) -> bytes:
    """Return a file's bytes."""
    with _clear_errors(path):
        return path.read_bytes()


def hash_file(path: Path) -> str:
    """The SHA-256 of a file, read in pieces because a video can be larger than memory."""
    with _clear_errors(path), path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


@contextmanager
def _clear_errors(path: Path) -> Iterator[None]:
    try:
        yield
    except FileNotFoundError as error:
        raise InputError(f"Can't find {path}.") from error
    except OSError as error:
        raise InputError(f"Can't read {path}: {error.strerror or error}.") from error


def read_input(path: Path) -> tuple[bytes, str]:
    """Return a file's bytes and its text, decoded as UTF-8 (a BOM is allowed)."""
    data = read_file(path)
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        message = f"{path.name} is not UTF-8 text. Save it as UTF-8 and try again."
        raise InputError(message) from error
    return data, text
