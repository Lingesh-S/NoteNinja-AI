"""WebVTT and SRT captions."""

import re

import webvtt
from webvtt.errors import MalformedCaptionError, MalformedFileError

from noteninja.errors import InputError
from noteninja.text import split_lines

_TIMESTAMP = re.compile(r"^(?:(\d+):)?(\d{1,2}):(\d{2})(?:[.,](\d{1,3}))?$")


def parse_timestamp(value: str) -> float:
    """Read HH:MM:SS.mmm, MM:SS.mmm or SRT's HH:MM:SS,mmm as seconds."""
    match = _TIMESTAMP.match(value.strip())
    if match is None:
        raise InputError(f"Can't read the timestamp {value!r}.")
    hours, minutes, seconds, fraction = match.groups()
    total = int(hours or 0) * 3600 + int(minutes) * 60 + int(seconds)
    millis = int(fraction.ljust(3, "0")) if fraction else 0
    return total + millis / 1000


def parse_captions(text: str, *, srt: bool, name: str) -> list[tuple[float, float, str]]:
    """Return (start, end, text) for every cue, with cue tags such as <v Speaker> removed."""
    try:
        captions = (
            webvtt.from_buffer(split_lines(text), format="srt") if srt else webvtt.from_string(text)
        )
    except (MalformedFileError, MalformedCaptionError) as error:
        kind = "SRT" if srt else "WebVTT"
        raise InputError(f"{name} isn't a valid {kind} file: {error}") from error
    return [
        (parse_timestamp(caption.start), parse_timestamp(caption.end), caption.text)
        for caption in captions.captions
    ]
