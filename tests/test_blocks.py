from pathlib import Path

import pytest

from noteninja.domain import NoteLine, Notes
from noteninja.errors import InputError
from noteninja.files import read_file
from noteninja.notes.blocks import Block, blocks_to_lines
from noteninja.notes.places import place, places


def test_blocks_become_markdown_lines() -> None:
    lines = blocks_to_lines(
        [
            Block("TCP", heading=1),
            Block("Loss", heading=2, page=2),
            Block("timeout", bullet=0, page=2),
            Block("halves cwnd", bullet=1, page=2),
            Block("first step", bullet=0, numbered=True, page=2),
        ]
    )
    assert [line.text for line in lines] == [
        "# TCP",
        "## Loss",
        "- timeout",
        "  - halves cwnd",
        "1. first step",
    ]
    assert lines[2].heading_path == ("TCP", "Loss")
    assert (lines[2].number, lines[2].page) == (3, 2)


def test_block_whitespace_is_collapsed_and_empty_blocks_skipped() -> None:
    lines = blocks_to_lines([Block("a\n b\t c"), Block("  "), Block("d")])
    assert [(line.number, line.text) for line in lines] == [(1, "a b c"), (2, "d")]


def notes(numbering: str = "line", page: int | None = None) -> Notes:
    lines = (
        NoteLine(number=1, text="intro", heading_path=(), page=page),
        NoteLine(number=2, text="## Loss", heading_path=("Loss",), page=page),
        NoteLine(number=3, text="- timeout", heading_path=("Loss",), page=page),
    )
    return Notes.model_validate(
        {"source": "n", "lines": lines, "sha256": "0" * 64, "numbering": numbering}
    )


def test_place_depends_on_the_kind_of_notes() -> None:
    assert place(notes(), 3) == "line 3"
    assert place(notes(page=2), 3) == "page 2"
    assert place(notes("paragraph"), 3) == 'under "Loss"'
    assert place(notes("paragraph"), 1) == "paragraph 1"


def test_places_are_not_repeated() -> None:
    assert places(notes(), [1]) == "on line 1"
    assert places(notes(), [1, 3]) == "on lines 1, 3"
    assert places(notes(page=2), [1, 3]) == "on page 2"
    assert places(notes("paragraph"), [1, 2, 3]) == 'in paragraph 1, under "Loss"'


def test_read_file_missing(tmp_path: Path) -> None:
    with pytest.raises(InputError, match="Can't find"):
        read_file(tmp_path / "nope.docx")
