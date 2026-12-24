"""Typed PDF notes, such as exports from OneNote, Word or Google Docs.

A PDF stores positioned text, not structure, so headings, lists and wrapped lines are worked out
from the size, weight and position of the text.
"""

import io
import logging
import math
import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from pypdf import PageObject, PasswordType, PdfReader
from pypdf.errors import DependencyError

from noteninja.errors import InputError
from noteninja.notes.blocks import WINGDINGS_ARROWS, Block

_A4 = (595.0, 842.0)
_HEADING_RATIO = 1.15
_MAX_SIZED_LEVEL = 3
_MAX_BOLD_HEADING_WORDS = 12
_MAX_LINE_GAP = 1.8  # of the font size: about one and a half lines
_CHAR_WIDTH = 0.5  # of the font size: the average for common text fonts
_ESTIMATE_TOLERANCE = 0.9  # for a line end worked out from the number of characters
_MEASURED_TOLERANCE = 0.97
_MIN_MEASURED_SHARE = 0.6  # a measured width far below the estimate missed part of the text
_MARGIN_ZONE = 0.1  # headers and footers sit in the outer tenth of the page
_SAME_INDENT = 4.0
_MARKER = re.compile(r"^(?:(?P<number>\d{1,3}[.)])|[•◦▪‣·●○■□\u2013*o-])(?:\s+(?P<text>.*))?$")
_BOLD_FONT = re.compile(r"bold|black|heavy", re.IGNORECASE)
# Symbol fonts are stored at F000 and up: Word's bullets and its automatic arrows.
_SYMBOLS = str.maketrans(
    {0xF0B7: "•", 0xF0A7: "▪", 0xF0D8: "‣"}
    | {
        code: unicodedata.normalize("NFKC", chr(code)) for code in range(0xFB00, 0xFB07)
    }  # ligatures
    | {0xF000 + code: arrow for code, arrow in WINGDINGS_ARROWS.items()}
)


@dataclass(frozen=True)
class TextRun:
    """Text drawn in one font at one position, in points from the bottom left of the page.

    `end` is where the text stops, when the PDF library could measure it.
    """

    page: int
    x: float
    y: float
    size: float
    bold: bool
    text: str
    end: float | None = None


@dataclass(frozen=True)
class _Line:
    page: int
    x: float
    y: float
    size: float
    bold: bool
    text: str
    marker: bool = False
    numbered: bool = False
    text_x: float = 0.0
    end: float | None = None


def parse_pdf(data: bytes, *, name: str) -> tuple[tuple[Block, ...], tuple[str, ...]]:
    """Return the document's headings, list items and paragraphs, and what couldn't be read."""
    # pypdf repairs small faults by itself and logs each one, which would clutter the terminal.
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and reader.decrypt("") is PasswordType.NOT_DECRYPTED:
            raise DependencyError("a password is needed")
        pages = list(enumerate(reader.pages, start=1))
        runs = [run for number, page in pages for run in _page_runs(number, page)]
        sizes = {number: _page_size(page) for number, page in pages}
        with_text = {run.page for run in runs}
        images = sum(_image_count(page) for number, page in pages if number in with_text)
    except DependencyError as error:  # also raised for encryption that needs an extra package
        raise InputError(
            f"{name} is protected with a password. Save a copy without one and try again."
        ) from error
    except Exception as error:  # a damaged file can fail anywhere in the PDF library
        raise InputError(
            f"{name} isn't a PDF NoteNinja can open. Export it again and retry."
        ) from error

    if not runs:
        raise InputError(
            f"{name} has no typed text. It looks scanned or handwritten, "
            "which NoteNinja can't read yet."
        )
    unread = []
    if images:
        unread.append(f"{images} image{'' if images == 1 else 's'}")
    empty = [str(number) for number, _ in pages if number not in with_text]
    if empty:
        unread.append(f"page{'' if len(empty) == 1 else 's'} {', '.join(empty)}")
    return runs_to_blocks(runs, sizes), tuple(unread)


def _page_runs(number: int, page: PageObject) -> list[TextRun]:
    runs: list[TextRun] = []

    def visit(text: str, cm: list[float], tm: list[float], font: Any, size: float) -> None:
        # The text matrix times the page's matrix gives the scale and position on the page.
        across, up = tm[2] * cm[0] + tm[3] * cm[2], tm[2] * cm[1] + tm[3] * cm[3]
        x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
        y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
        if not text.strip():
            # After each piece of text pypdf reports an empty one, at the place the text ended.
            if runs and runs[-1].end is None and abs(runs[-1].y - y) < 1 and x > runs[-1].x:
                runs[-1] = replace(runs[-1], end=x)
            return
        bold = bool(_BOLD_FONT.search(str((font or {}).get("/BaseFont", ""))))
        runs.append(TextRun(number, x, y, size * math.hypot(across, up), bold, text))

    page.extract_text(visitor_text=visit)
    return runs


def _page_size(page: PageObject) -> tuple[float, float]:
    return float(page.mediabox.width), float(page.mediabox.height)


def _image_count(page: PageObject) -> int:
    return len(page.images)


def runs_to_blocks(
    runs: Sequence[TextRun], page_sizes: Mapping[int, tuple[float, float]] | None = None
) -> tuple[Block, ...]:
    """Work out headings, list items and paragraphs from positioned text."""
    sizes = page_sizes or {}
    lines = _without_headers_and_footers(_lines(runs), sizes)
    lines = [_split_marker(line) for line in _join_wrapped(lines, sizes)]
    level_of = _heading_levels(lines)
    blocks: list[Block] = []
    indents: list[float] = []
    for line in lines:
        level = level_of(line)
        if level is not None or not line.marker:
            indents.clear()
            blocks.append(Block(line.text, heading=level, page=line.page))
            continue
        while indents and line.x < indents[-1] - _SAME_INDENT:
            indents.pop()
        if not indents or line.x > indents[-1] + _SAME_INDENT:
            indents.append(line.x)
        blocks.append(
            Block(line.text, bullet=len(indents) - 1, numbered=line.numbered, page=line.page)
        )
    return tuple(blocks)


def _lines(runs: Sequence[TextRun]) -> list[_Line]:
    """Group runs that share a baseline, from the top of each page to the bottom."""
    lines: list[list[TextRun]] = []
    for run in sorted(runs, key=lambda run: (run.page, -run.y)):
        last = lines[-1][0] if lines else None
        if last and last.page == run.page and last.y - run.y < 0.5 * max(last.size, run.size):
            lines[-1].append(run)
        else:
            lines.append([run])
    return [_line(sorted(group, key=lambda run: run.x)) for group in lines]


def _line(runs: Sequence[TextRun]) -> _Line:
    texts = [run.text.translate(_SYMBOLS) for run in runs]
    # A bullet or number is drawn on its own, and nothing but the gap separates it from the text.
    lone_marker = len(runs) > 1 and _MARKER.match(texts[0].strip()) is not None
    if lone_marker:
        texts[0] = texts[0].strip() + " "
    words = runs[1:] if lone_marker else runs
    chars: Counter[float] = Counter()
    for run in words:
        chars[round(run.size, 1)] += len(run.text.strip())
    return _Line(
        page=runs[0].page,
        x=runs[0].x,
        y=max(words, key=lambda run: len(run.text)).y,
        size=chars.most_common(1)[0][0],
        bold=all(run.bold for run in words),
        text=" ".join("".join(texts).split()),
        text_x=words[0].x,
        end=_measured_end(runs[-1]),
    )


def _measured_end(run: TextRun) -> float | None:
    estimate = len(run.text.strip()) * _CHAR_WIDTH * run.size
    if run.end is None or run.end - run.x < _MIN_MEASURED_SHARE * estimate:
        return None
    return run.end


def _without_headers_and_footers(
    lines: list[_Line], sizes: Mapping[int, tuple[float, float]]
) -> list[_Line]:
    """Drop margin lines that repeat, apart from their numbers, on every page with text."""
    pages = {line.page for line in lines}
    if len(pages) < 2:
        return lines
    seen: dict[str, set[int]] = defaultdict(set)
    margin: dict[int, str] = {}
    for position, line in enumerate(lines):
        height = sizes.get(line.page, _A4)[1]
        if not _MARGIN_ZONE * height <= line.y <= (1 - _MARGIN_ZONE) * height:
            margin[position] = re.sub(r"\d+", "", line.text)
            seen[margin[position]].add(line.page)
    return [
        line
        for position, line in enumerate(lines)
        if position not in margin or seen[margin[position]] != pages
    ]


def _join_wrapped(lines: Sequence[_Line], sizes: Mapping[int, tuple[float, float]]) -> list[_Line]:
    """Put a paragraph that was wrapped at the page's edge back on one line."""
    left = {
        page: min(line.x for line in lines if line.page == page)
        for page in {line.page for line in lines}
    }
    joined: list[_Line] = []
    previous: _Line | None = None  # the last physical line, not yet joined
    for line in lines:
        if previous is not None and _continues(
            previous, line, sizes.get(previous.page, _A4)[0] - left[previous.page]
        ):
            joined[-1] = replace(joined[-1], text=f"{joined[-1].text} {line.text}")
            previous = replace(line, text_x=previous.text_x)
        else:
            joined.append(line)
            previous = line
    return joined


def _continues(previous: _Line, line: _Line, right_margin: float) -> bool:
    """Whether `line` is the rest of `previous`: its first word didn't fit on that line."""
    if line.size != previous.size or line.bold != previous.bold or _MARKER.match(line.text):
        return False
    if abs(line.x - previous.text_x) > 2 * line.size:
        return False
    if line.page == previous.page:
        if previous.y - line.y > _MAX_LINE_GAP * line.size:
            return False
    elif not line.text[0].islower():
        return False
    char = _CHAR_WIDTH * previous.size
    first_word = (1 + len(line.text.split(" ", 1)[0])) * char
    if previous.end is not None:
        return previous.end + first_word >= _MEASURED_TOLERANCE * right_margin
    return previous.x + len(previous.text) * char + first_word >= _ESTIMATE_TOLERANCE * right_margin


def _split_marker(line: _Line) -> _Line:
    match = _MARKER.match(line.text)
    if match is None or not match["text"]:
        return line
    return replace(line, text=match["text"], marker=True, numbered=match["number"] is not None)


def _heading_levels(lines: Sequence[_Line]) -> Callable[[_Line], int | None]:
    """A function that gives a line's heading level: by size, then bold lines one level below."""
    chars: Counter[float] = Counter()
    for line in lines:
        chars[line.size] += len(line.text)
    body = max(chars, key=lambda size: (chars[size], -size)) if chars else 0.0
    larger = sorted((size for size in chars if size >= _HEADING_RATIO * body), reverse=True)
    levels = {size: min(i, _MAX_SIZED_LEVEL) for i, size in enumerate(larger, start=1)}
    bold_level = max(levels.values(), default=0) + 1
    # Where most of the text is bold, bold says nothing about headings.
    bold_chars = sum(len(line.text) for line in lines if line.bold)
    bold_stands_out = bold_chars <= sum(chars.values()) / 2

    def level_of(line: _Line) -> int | None:
        if line.size in levels:
            return levels[line.size]
        titled = not line.marker and not line.text.endswith(".")
        short = len(line.text.split()) <= _MAX_BOLD_HEADING_WORDS
        return bold_level if line.bold and bold_stands_out and titled and short else None

    return level_of
