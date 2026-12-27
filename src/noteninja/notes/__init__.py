"""Note readers: a notes file in, numbered Notes out."""

import hashlib
from pathlib import Path

from noteninja.domain import Notes
from noteninja.errors import InputError
from noteninja.files import read_file, read_input
from noteninja.notes.blocks import blocks_to_lines
from noteninja.notes.docx import parse_docx
from noteninja.notes.markdown import parse_note_lines
from noteninja.notes.pdf import parse_pdf

SUPPORTED_NOTES_SUFFIXES = (".md", ".markdown", ".txt", ".docx", ".pdf")

_DOCUMENT_READERS = {".docx": parse_docx, ".pdf": parse_pdf}

__all__ = ["SUPPORTED_NOTES_SUFFIXES", "parse_note_lines", "read_notes"]


def read_notes(path: Path) -> Notes:
    """Read notes and number their lines.

    For Markdown and text, blank lines are kept so numbers match the file. For Word and PDF,
    each paragraph is a line.
    """
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_NOTES_SUFFIXES:
        raise InputError(
            f"{path.name} isn't a supported notes file. "
            f"Use one of: {', '.join(SUPPORTED_NOTES_SUFFIXES)}."
        )
    if suffix in _DOCUMENT_READERS:
        data = read_file(path)
        blocks, unread = _DOCUMENT_READERS[suffix](data, name=path.name)
        notes = Notes(
            source=path.name,
            lines=blocks_to_lines(blocks),
            sha256=hashlib.sha256(data).hexdigest(),
            numbering="paragraph" if suffix == ".docx" else "line",
            unread=unread,
        )
    else:
        data, text = read_input(path)
        notes = Notes(
            source=path.name,
            lines=parse_note_lines(text, markdown=suffix != ".txt"),
            sha256=hashlib.sha256(data).hexdigest(),
        )
    if not any(line.text.strip() for line in notes.lines):
        raise InputError(f"{path.name} is empty.")
    return notes
