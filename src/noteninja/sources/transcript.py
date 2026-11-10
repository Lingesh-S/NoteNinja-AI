"""Plain-text transcripts with [mm:ss] or [hh:mm:ss] line prefixes."""

import re

from noteninja.errors import InputError
from noteninja.sources.captions import parse_timestamp
from noteninja.text import split_lines

_LINE = re.compile(r"^\[(\d{1,2}(?::\d{2}){1,2}(?:[.,]\d{1,3})?)\]\s*(.*)$")
_MIN_LAST_LINE_SECONDS = 2.0
_WORDS_PER_SECOND = 2.5


def parse_timestamped_text(text: str, *, name: str) -> list[tuple[float, float, str]]:
    """Return (start, end, text) per timestamped line; untimed lines continue the line before."""
    entries: list[tuple[float, list[str]]] = []
    for line in split_lines(text):
        match = _LINE.match(line.strip())
        if match:
            entries.append((parse_timestamp(match.group(1)), [match.group(2)]))
        elif entries and line.strip():
            entries[-1][1].append(line.strip())
    if not entries:
        raise InputError(
            f"{name} has no timestamped lines. Start each line with a timestamp like [01:23]."
        )
    rows: list[tuple[float, float, str]] = []
    for position, (start, parts) in enumerate(entries):
        line_text = " ".join(parts)
        if position + 1 < len(entries):
            end = entries[position + 1][0]
        else:
            end = start + max(_MIN_LAST_LINE_SECONDS, len(line_text.split()) / _WORDS_PER_SECOND)
        rows.append((start, end, line_text))
    return rows
