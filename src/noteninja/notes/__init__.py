"""Note readers: a Markdown or text file in, numbered Notes out."""

import hashlib
from pathlib import Path

from noteninja.domain import Notes
from noteninja.errors import InputError
from noteninja.files import read_input
from noteninja.notes.markdown import parse_note_lines

SUPPORTED_NOTES_SUFFIXES = (".md", ".markdown", ".txt")

__all__ = ["SUPPORTED_NOTES_SUFFIXES", "parse_note_lines", "read_notes"]


def read_notes(path: Path) -> Notes:
    """Read .md, .markdown or .txt notes. Blank lines are kept so numbers match the file."""
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_NOTES_SUFFIXES:
        raise InputError(
            f"{path.name} isn't a supported notes file. "
            f"Use one of: {', '.join(SUPPORTED_NOTES_SUFFIXES)}."
        )
    data, text = read_input(path)
    lines = parse_note_lines(text, markdown=suffix != ".txt")
    if not any(line.text.strip() for line in lines):
        raise InputError(f"{path.name} is empty.")
    return Notes(source=path.name, lines=lines, sha256=hashlib.sha256(data).hexdigest())
