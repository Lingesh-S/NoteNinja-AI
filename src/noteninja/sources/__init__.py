"""Lecture readers: captions or a timestamped transcript in, a Transcript out."""

import hashlib
from pathlib import Path

from pydantic import ValidationError

from noteninja.domain import Transcript
from noteninja.errors import InputError
from noteninja.files import read_input
from noteninja.sources.captions import parse_captions, parse_timestamp
from noteninja.sources.cleanup import (
    MAX_SEGMENT_SECONDS,
    MAX_SEGMENT_WORDS,
    SPLIT_CHUNK_WORDS,
    clean_segments,
)
from noteninja.sources.media import MEDIA_SUFFIXES, is_recording, transcribe_lecture
from noteninja.sources.transcript import parse_timestamped_text

SUPPORTED_LECTURE_SUFFIXES = (".vtt", ".srt", ".txt")

__all__ = [
    "MAX_SEGMENT_SECONDS",
    "MAX_SEGMENT_WORDS",
    "MEDIA_SUFFIXES",
    "SPLIT_CHUNK_WORDS",
    "SUPPORTED_LECTURE_SUFFIXES",
    "clean_segments",
    "is_recording",
    "parse_timestamp",
    "read_lecture",
    "transcribe_lecture",
]


def read_lecture(path: Path) -> Transcript:
    """Read a .vtt, .srt or timestamped .txt lecture file. Recordings: transcribe_lecture."""
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_LECTURE_SUFFIXES:
        supported = ", ".join((*SUPPORTED_LECTURE_SUFFIXES, *MEDIA_SUFFIXES))
        raise InputError(f"{path.name} isn't a supported lecture file. Use one of: {supported}.")
    data, text = read_input(path)
    if suffix == ".txt":
        raw = parse_timestamped_text(text, name=path.name)
    else:
        raw = parse_captions(text, srt=suffix == ".srt", name=path.name)
    try:
        segments = clean_segments(raw)
        if not segments:
            raise InputError(f"{path.name} has no usable text.")
        digest = hashlib.sha256(data).hexdigest()
        return Transcript(source=path.name, segments=segments, sha256=digest)
    except ValidationError as error:
        problem = error.errors()[0]["msg"]
        raise InputError(f"{path.name} has invalid cue timing: {problem}") from error
