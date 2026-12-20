"""Building a long lecture out of short ones, for timing a review of a full lecture hour."""

from collections.abc import Sequence
from pathlib import Path

from noteninja.sources import read_lecture

_GAP_SECONDS = 2.0


def parts_for(paths: Sequence[Path], target_seconds: float) -> list[Path]:
    """Cycle through the lectures until their total length reaches the target."""
    durations = {path: read_lecture(path).segments[-1].end for path in paths}
    parts: list[Path] = []
    offset = 0.0
    while True:
        path = paths[len(parts) % len(paths)]
        parts.append(path)
        end = offset + durations[path]  # the gap after the last part never plays
        if end >= target_seconds:
            return parts
        offset = end + _GAP_SECONDS


def concatenate_vtt(paths: Sequence[Path], target_seconds: float = 3600.0) -> str:
    """One WebVTT document that plays the lectures back to back, at least `target_seconds` long."""
    lines = ["WEBVTT", ""]
    offset = 0.0
    for path in parts_for(paths, target_seconds):
        segments = read_lecture(path).segments
        for segment in segments:
            start, end = offset + segment.start, offset + segment.end
            lines += [f"{_stamp(start)} --> {_stamp(end)}", segment.text, ""]
        offset += segments[-1].end + _GAP_SECONDS
    return "\n".join(lines)


def concatenate_notes(paths: Sequence[Path]) -> str:
    """The matching notes, one "# Part n" section per lecture."""
    sections = [
        f"# Part {number}\n\n{path.read_text(encoding='utf-8').strip()}\n"
        for number, path in enumerate(paths, start=1)
    ]
    return "\n".join(sections)


def _stamp(seconds: float) -> str:
    millis = round(seconds * 1000)
    hours, rest = divmod(millis, 3_600_000)
    minutes, rest = divmod(rest, 60_000)
    secs, millis = divmod(rest, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{millis:03d}"
