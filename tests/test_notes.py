import hashlib
from pathlib import Path

import pytest

from noteninja.domain import NoteLine
from noteninja.errors import InputError
from noteninja.notes import parse_note_lines, read_notes

FIX = Path(__file__).parent / "fixtures" / "notes"


def by_text(lines: tuple[NoteLine, ...]) -> dict[str, NoteLine]:
    return {line.text: line for line in lines}


def test_heading_paths() -> None:
    lines = by_text(read_notes(FIX / "basic.md").lines)
    assert lines["Notes from lecture 7."].heading_path == ("TCP",)
    assert lines["## Flow control"].heading_path == ("TCP", "Flow control")
    assert lines["- receiver advertises rwnd"].heading_path == ("TCP", "Flow control")
    assert lines["- rwnd is sent in every ACK"].heading_path == ("TCP", "Flow control", "Details")
    assert lines["- routing"].heading_path == ("Next week",)


def test_line_numbers_include_blank_lines() -> None:
    notes = read_notes(FIX / "basic.md")
    file_lines = (FIX / "basic.md").read_text(encoding="utf-8").splitlines()
    assert [line.number for line in notes.lines] == list(range(1, len(file_lines) + 1))
    assert notes.lines[1].text == ""
    assert notes.source == "basic.md"
    assert notes.sha256 == hashlib.sha256((FIX / "basic.md").read_bytes()).hexdigest()


@pytest.mark.parametrize("separator", ["\x0b", "\x0c", "\x1c", "\x85", chr(0x2028), chr(0x2029)])
def test_only_real_line_breaks_start_a_line(separator: str) -> None:
    # Soft breaks pasted from Word or PowerPoint arrive as a vertical tab; editors don't count
    # them, so neither may the line numbers.
    text = f"# TCP\nslow start{separator}doubles cwnd\n\ntimeout -> cwnd halves\n"
    lines = parse_note_lines(text, markdown=True)
    assert [line.number for line in lines if line.text == "timeout -> cwnd halves"] == [4]
    assert len(lines) == 4


def test_lone_carriage_returns_are_line_breaks() -> None:
    lines = parse_note_lines("# A\rone\rtwo\r", markdown=True)
    assert [line.text for line in lines] == ["# A", "one", "two"]


def test_bom_and_crlf(tmp_path: Path) -> None:
    (tmp_path / "n.md").write_bytes(b"\xef\xbb\xbf# A\r\nline\r\n")
    lines = read_notes(tmp_path / "n.md").lines
    assert [line.text for line in lines] == ["# A", "line"]
    assert lines[1].heading_path == ("A",)


def test_code_block_hash_not_heading() -> None:
    lines = by_text(read_notes(FIX / "basic.md").lines)
    comment = "# this is a comment inside a code block, not a heading"
    assert lines[comment].heading_path == ("TCP", "Flow control", "Details")


def test_closing_hashes_removed_from_heading() -> None:
    lines = parse_note_lines("## Flow control ##\ntext\n", markdown=True)
    assert lines[1].heading_path == ("Flow control",)


def test_txt_has_no_headings(tmp_path: Path) -> None:
    (tmp_path / "n.txt").write_text("# not a heading\nplain line\n", encoding="utf-8")
    assert all(line.heading_path == () for line in read_notes(tmp_path / "n.txt").lines)


def test_empty_notes(tmp_path: Path) -> None:
    (tmp_path / "n.md").write_text("  \n\n\t\n", encoding="utf-8")
    with pytest.raises(InputError, match="empty"):
        read_notes(tmp_path / "n.md")


def test_non_utf8_notes(tmp_path: Path) -> None:
    (tmp_path / "n.md").write_bytes(b"caf\xe9")
    with pytest.raises(InputError, match="UTF-8"):
        read_notes(tmp_path / "n.md")


def test_unsupported_notes(tmp_path: Path) -> None:
    (tmp_path / "n.odt").write_bytes(b"PK")
    with pytest.raises(InputError, match=r"\.md, \.markdown, \.txt, \.docx, \.pdf"):
        read_notes(tmp_path / "n.odt")
