from pathlib import Path

import pytest
from pdf_builder import Annotation, Text, build_pdf

from noteninja.domain import Notes
from noteninja.errors import InputError
from noteninja.notes import read_notes
from noteninja.notes.pdf import TextRun, runs_to_blocks

BULLET = "\u2022"
LONG = "a full line of ordinary notes that really does reach the margin on the right side of a page"


def read(data: bytes, folder: Path) -> Notes:
    (folder / "n.pdf").write_bytes(data)
    return read_notes(folder / "n.pdf")


def texts(notes: Notes) -> list[str]:
    return [line.text for line in notes.lines]


def test_headings_from_size(tmp_path: Path) -> None:
    page = [
        Text(72, 800, 20, "TCP"),
        Text(72, 770, 11, LONG + "."),
        Text(72, 740, 16, "Loss"),
        Text(72, 710, 13, "Timeouts"),
        Text(72, 690, 11, "cwnd drops to 1"),
        Text(72, 660, 16, "Recovery"),
    ]
    notes = read(build_pdf(page), tmp_path)
    assert texts(notes) == [
        "# TCP",
        LONG + ".",
        "## Loss",
        "### Timeouts",
        "cwnd drops to 1",
        "## Recovery",
    ]
    assert notes.lines[4].heading_path == ("TCP", "Loss", "Timeouts")
    assert [line.page for line in notes.lines] == [1] * 6
    assert notes.numbering == "line"


def test_bold_line_is_heading(tmp_path: Path) -> None:
    page = [
        Text(72, 800, 16, "TCP"),
        Text(72, 770, 11, "Loss", bold=True),
        Text(72, 750, 11, "A bold sentence is only emphasis.", bold=True),
        Text(72, 730, 11, "timeout", bold=True),
        Text(120, 730, 11, "drops cwnd to 1"),
        Text(72, 700, 11, LONG),
    ]
    assert texts(read(build_pdf(page), tmp_path)) == [
        "# TCP",
        "## Loss",
        "A bold sentence is only emphasis.",
        "timeout drops cwnd to 1",
        LONG,
    ]


def test_bold_headings_without_larger_text(tmp_path: Path) -> None:
    page = [Text(72, 800, 11, "Loss", bold=True), Text(72, 780, 11, "two signals")]
    assert texts(read(build_pdf(page), tmp_path)) == ["# Loss", "two signals"]


def test_bullets_and_depth(tmp_path: Path) -> None:
    page = [
        Text(72, 800, 11, "two signals:"),
        Text(90, 780, 11, BULLET),
        Text(108, 780, 11, "timeout"),
        Text(126, 760, 11, "o"),
        Text(144, 760, 11, "cwnd = 1"),
        Text(90, 740, 11, BULLET + " duplicate ACKs"),
        Text(90, 720, 11, "1. first"),
        Text(90, 700, 11, "2) second"),
        Text(90, 680, 11, "- dash"),
    ]
    assert texts(read(build_pdf(page), tmp_path)) == [
        "two signals:",
        "- timeout",
        "  - cwnd = 1",
        "- duplicate ACKs",
        "1. first",
        "1. second",
        "- dash",
    ]


def test_marker_needs_a_space(tmp_path: Path) -> None:
    page = [
        Text(72, 800, 11, "-5 degrees"),
        Text(72, 780, 11, "3.5 seconds"),
        Text(72, 760, 11, "ok"),
    ]
    assert texts(read(build_pdf(page), tmp_path)) == ["-5 degrees", "3.5 seconds", "ok"]


def test_wrapped_bullet_is_one_line(tmp_path: Path) -> None:
    page = [
        Text(90, 800, 11, BULLET),
        Text(108, 800, 11, LONG),
        Text(108, 786, 11, "and then wraps"),
        Text(90, 772, 11, BULLET),
        Text(108, 772, 11, "next"),
    ]
    assert texts(read(build_pdf(page), tmp_path)) == [f"- {LONG} and then wraps", "- next"]


def test_short_lines_stay_separate(tmp_path: Path) -> None:
    page = [
        Text(72, 800, 11, LONG),
        Text(72, 770, 11, "a new paragraph after a gap"),
        Text(72, 756, 11, "short"),
        Text(72, 742, 11, "also short"),
    ]
    assert texts(read(build_pdf(page), tmp_path)) == [
        LONG,
        "a new paragraph after a gap",
        "short",
        "also short",
    ]


def test_wrap_continues_on_the_next_page(tmp_path: Path) -> None:
    first = [Text(72, 800, 11, LONG), Text(72, 60, 11, LONG)]
    second = [Text(72, 800, 11, "and its end."), Text(72, 780, 11, "next")]
    notes = read(build_pdf(first, second), tmp_path)
    assert texts(notes) == [LONG, f"{LONG} and its end.", "next"]
    assert [line.page for line in notes.lines] == [1, 1, 2]


def test_page_footer_removed(tmp_path: Path) -> None:
    pages = [
        [Text(72, 800, 11, text), Text(72, 400, 11, "same middle"), Text(280, 30, 9, f"Page {n}")]
        for n, text in ((1, "first"), (2, "second"))
    ]
    notes = read(build_pdf(*pages), tmp_path)
    assert texts(notes) == ["first", "same middle", "second", "same middle"]
    assert [line.page for line in notes.lines] == [1, 1, 2, 2]


def test_single_page_keeps_its_last_line(tmp_path: Path) -> None:
    page = [Text(72, 800, 11, "first"), Text(72, 700, 11, "last")]
    assert texts(read(build_pdf(page), tmp_path)) == ["first", "last"]


def test_word_arrow_in_a_symbol_font() -> None:
    runs = [
        TextRun(1, 72, 800, 11, False, "timeout "),
        TextRun(1, 120, 800, 11, False, "\uf0e0"),
        TextRun(1, 135, 800, 11, False, " cwnd = 1"),
        TextRun(1, 72, 780, 11, False, "\uf0b7"),
        TextRun(1, 90, 780, 11, False, "ACKs"),
    ]
    assert [(b.text, b.bullet) for b in runs_to_blocks(runs)] == [
        ("timeout -> cwnd = 1", None),
        ("ACKs", 0),
    ]


def test_unread_page(tmp_path: Path) -> None:
    text = [Text(72, 800, 11, "typed")]
    assert read(build_pdf(text, []), tmp_path).unread == ("page 2",)
    assert read(build_pdf(text, [], []), tmp_path).unread == ("pages 2, 3",)
    assert read(build_pdf(text), tmp_path).unread == ()


def test_scanned_pdf(tmp_path: Path) -> None:
    with pytest.raises(InputError, match="scanned or handwritten"):
        read(build_pdf([], []), tmp_path)


def test_password(tmp_path: Path) -> None:
    text = [Text(72, 800, 11, "secret")]
    with pytest.raises(InputError, match="password"):
        read(build_pdf(text, password="hunter2"), tmp_path)
    # An empty password only limits printing or copying; every viewer opens such a file.
    assert texts(read(build_pdf(text, password=""), tmp_path)) == ["secret"]


@pytest.mark.parametrize("data", [b"", b"not a pdf", b"%PDF-1.7\nbroken"])
def test_not_a_pdf(data: bytes, tmp_path: Path) -> None:
    with pytest.raises(InputError, match="isn't a PDF NoteNinja can open"):
        read(data, tmp_path)


def test_ligatures_become_letters() -> None:
    # Many fonts draw "ff", "fi" and "fl" as one character, and the PDF stores that character.
    runs = [TextRun(1, 72, 800, 11, False, "router bu\ufb00ers over\ufb02ow")]
    assert runs_to_blocks(runs)[0].text == "router buffers overflow"


def test_measured_width_beats_the_estimate() -> None:
    # In a narrow font 95 characters end at 508 of 612 points, so the next line is a new note.
    long = "x" * 95
    following = TextRun(1, 80, 786, 11, False, "cwnd = data in flight")
    apart = [TextRun(1, 80, 800, 11, False, long, end=508), following]
    wrapped = [TextRun(1, 80, 800, 11, False, long, end=528), following]
    heading = TextRun(1, 50, 830, 11, False, "Title")
    sizes = {1: (612.0, 792.0)}
    assert len(runs_to_blocks([heading, *apart], sizes)) == 3
    assert len(runs_to_blocks([heading, *wrapped], sizes)) == 2


def test_superscripts_and_subscripts() -> None:
    runs = [
        TextRun(1, 72, 800, 11, False, "x", end=78),
        TextRun(1, 78, 797, 7, False, "i", end=80),
        TextRun(1, 82, 800, 11, False, "= 2", end=100),
        TextRun(1, 100, 804, 7, False, "10", end=107),
        TextRun(1, 109, 800, 11, False, "after the 1", end=160),
        TextRun(1, 160, 804, 7, False, "st", end=166),
        TextRun(1, 168, 800, 11, False, "loss", end=190),
        TextRun(1, 72, 785, 11, False, "next", end=95),
    ]
    assert [block.text for block in runs_to_blocks(runs)] == [
        "x_i = 2^10 after the 1st loss",
        "next",
    ]


def test_table_cells_are_not_glued_together() -> None:
    measured = [
        TextRun(1, 72, 800, 11, False, "timeout", end=110),
        TextRun(1, 200, 800, 11, False, "cwnd = 1", end=245),
        TextRun(1, 72, 780, 11, False, "du", end=84),
        TextRun(1, 84.2, 780, 11, True, "p ACK", end=115),
    ]
    assert [block.text for block in runs_to_blocks(measured)] == ["timeout cwnd = 1", "dup ACK"]
    unmeasured = [
        TextRun(1, 72, 800, 11, False, "timeout"),
        TextRun(1, 200, 800, 11, False, "cwnd = 1"),
    ]
    assert runs_to_blocks(unmeasured)[0].text == "timeout cwnd = 1"


def test_partly_bold_paragraph_that_wraps(tmp_path: Path) -> None:
    page = [
        Text(72, 800, 11, LONG),
        Text(72, 786, 11, "halves the window", bold=True),
        Text(72, 760, 11, "next note"),
    ]
    assert texts(read(build_pdf(page), tmp_path)) == [f"{LONG} halves the window", "next note"]


def test_numbered_headings_at_the_top_of_pages_are_kept(tmp_path: Path) -> None:
    pages = [
        [
            Text(72, 815, 9, "TCP notes", bold=True),
            Text(72, 790, 16, f"Lecture {number}"),
            Text(72, 740, 11, f"about topic {number}"),
        ]
        for number in (1, 2)
    ]
    assert texts(read(build_pdf(*pages), tmp_path)) == [
        "# Lecture 1",
        "about topic 1",
        "# Lecture 2",
        "about topic 2",
    ]


def test_typed_annotations_are_read_and_ink_is_named(tmp_path: Path) -> None:
    first, second = [Text(72, 800, 11, "slide text")], [Text(72, 800, 11, "page two")]
    data = build_pdf(
        first,
        second,
        annotations=[
            Annotation("/FreeText", "cwnd = 1\rafter a timeout"),
            Annotation("/Text", "ask about RTT"),
            Annotation("/Ink"),
            Annotation("/Link", "ignored"),
        ],
    )
    notes = read(data, tmp_path)
    assert texts(notes) == [
        "slide text",
        "cwnd = 1",
        "after a timeout",
        "ask about RTT",
        "page two",
    ]
    assert [line.page for line in notes.lines] == [1, 1, 1, 1, 2]
    assert notes.unread == ("1 drawing",)


def test_only_annotations(tmp_path: Path) -> None:
    notes = read(build_pdf([], annotations=[Annotation("/FreeText", "cwnd = 1")]), tmp_path)
    assert texts(notes) == ["cwnd = 1"]
    assert notes.unread == ()


def test_text_is_measured_with_the_fonts_own_widths(tmp_path: Path) -> None:
    # In Helvetica "iiii" is four narrow letters and "WWWW" four wide ones. At 10 points they end
    # at 80.9 and 109.8, so the same start is a new column for one and the same word for the other.
    page = [
        Text(72, 800, 10, "iiii"),
        Text(110, 800, 10, "next"),
        Text(72, 780, 10, "WWWW"),
        Text(110, 780, 10, "next", bold=True),
    ]
    assert texts(read(build_pdf(page), tmp_path)) == ["iiii next", "WWWWnext"]


def test_unknown_font_widths_fall_back_to_an_estimate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("noteninja.notes.pdf._text_width", lambda font: None)
    page = [Text(72, 800, 11, LONG), Text(72, 786, 11, "and then wraps"), Text(72, 772, 11, "next")]
    assert texts(read(build_pdf(page), tmp_path)) == [f"{LONG} and then wraps", "next"]
