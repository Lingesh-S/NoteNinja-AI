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
from noteninja.notes.blocks import WINGDINGS_ARROWS, Block, reads_as_title
from noteninja.notes.equations import script

_A4 = (595.0, 842.0)
_HEADING_RATIO = 1.15
_MAX_SIZED_LEVEL = 3
_MAX_LINE_GAP = 1.8  # of the font size: about one and a half lines
_CHAR_WIDTH = 0.5  # of the font size: the average for common text fonts
_ESTIMATE_TOLERANCE = 0.9  # for a line end worked out from the number of characters
_MEASURED_TOLERANCE = 0.97
_MARGIN_ZONE = 0.1  # headers and footers sit in the outer tenth of the page
_SAME_INDENT = 4.0
_VISIBLE_GAP = 0.15  # of the font size: a little less than a narrow space
_WIDEST_CHAR = 0.9  # of the font size, for text whose width isn't known
_SCRIPT_SIZE = 0.9  # a power or index is smaller than the text beside it,
_SCRIPT_SHIFT = 0.1  # and raised or lowered by more than this much of the font size
_TYPED_ANNOTATIONS = {"/FreeText", "/Text"}  # text boxes and sticky notes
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

    `end` is where the text stops, when the font gives the widths of its letters.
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
        with_text: set[int | None] = {run.page for run in runs}
        comments = [block for number, page in pages for block in _comments(number, page)]
        with_text |= {comment.page for comment in comments}
        images = sum(_image_count(page) for number, page in pages if number in with_text)
        drawings = sum(kind == "/Ink" for _, page in pages for kind, _ in _annotations(page))
    except DependencyError as error:  # also raised for encryption that needs an extra package
        raise InputError(
            f"{name} is protected with a password. Save a copy without one and try again."
        ) from error
    except Exception as error:  # a damaged file can fail anywhere in the PDF library
        raise InputError(
            f"{name} isn't a PDF NoteNinja can open. Export it again and retry."
        ) from error

    if not runs and not comments:
        raise InputError(
            f"{name} has no typed text. It looks scanned or handwritten, "
            "which NoteNinja can't read yet."
        )
    counts = {"image": images, "drawing": drawings}
    unread = [f"{n} {noun}{'' if n == 1 else 's'}" for noun, n in counts.items() if n]
    empty = [str(number) for number, _ in pages if number not in with_text]
    if empty:
        unread.append(f"page{'' if len(empty) == 1 else 's'} {', '.join(empty)}")
    blocks = [*runs_to_blocks(runs, sizes), *comments]
    return tuple(sorted(blocks, key=lambda block: block.page or 0)), tuple(unread)


def _page_runs(number: int, page: PageObject) -> list[TextRun]:
    runs: list[TextRun] = []
    widths: dict[int, Callable[[str], float] | None] = {}

    def visit(text: str, cm: list[float], tm: list[float], font: Any, size: float) -> None:
        if not text.strip():
            return
        # The text matrix times the page's matrix gives the scale and position on the page.
        across, up = tm[2] * cm[0] + tm[3] * cm[2], tm[2] * cm[1] + tm[3] * cm[3]
        x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
        y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
        if id(font) not in widths:
            widths[id(font)] = _text_width(font)
        width = widths[id(font)]
        end = x + width(text) * size * (tm[0] * cm[0] + tm[1] * cm[2]) if width else None
        bold = bool(_BOLD_FONT.search(str((font or {}).get("/BaseFont", ""))))
        runs.append(TextRun(number, x, y, size * math.hypot(across, up), bold, text, end))

    page.extract_text(visitor_text=visit)
    return runs


def _text_width(font: Any) -> Callable[[str], float] | None:
    """A function that measures text in this font, at size 1, or None if the font can't say."""
    try:
        # Not part of pypdf's public interface, so a new version may move it. Line ends are then
        # estimated from the number of letters.
        from pypdf.generic._font import Font

        details = Font.from_font_resource(font)
        # Widths are stored by character code. Look the code up from the letter it stands for.
        encoding = details.encoding if isinstance(details.encoding, dict) else {}
        codes = {letter: chr(code) for code, letter in encoding.items()}
        codes |= {letter: code for code, letter in details.character_map.items()}
        widths = details.character_widths
        default = widths["default"]
    except Exception:
        return None
    return lambda text: sum(widths.get(codes.get(c, c), default) for c in text.rstrip("\n")) / 1000


def _page_size(page: PageObject) -> tuple[float, float]:
    return float(page.mediabox.width), float(page.mediabox.height)


def _annotations(page: PageObject) -> list[tuple[str, str]]:
    """The kind and text of everything added on top of the page in a PDF viewer."""
    found = [item.get_object() for item in page.annotations or ()]
    return [(str(item.get("/Subtype", "")), str(item.get("/Contents") or "")) for item in found]


def _comments(number: int, page: PageObject) -> list[Block]:
    return [
        Block(line, page=number)
        for kind, text in _annotations(page)
        if kind in _TYPED_ANNOTATIONS
        for line in text.splitlines()
        if line.strip()
    ]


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
        # The largest run is the text itself; a raised power beside it comes first in this order.
        last = max(lines[-1], key=lambda run: run.size) if lines else None
        if last and last.page == run.page and last.y - run.y < 0.5 * max(last.size, run.size):
            lines[-1].append(run)
        else:
            lines.append([run])
    return [_line(sorted(group, key=lambda run: run.x)) for group in lines]


def _line(runs: Sequence[TextRun]) -> _Line:
    # A bullet or number is drawn on its own, and nothing but the gap separates it from the text.
    first = runs[0].text.translate(_SYMBOLS).strip()
    marker = f"{first} " if len(runs) > 1 and _MARKER.match(first) else ""
    words = runs[1:] if marker else runs
    chars: Counter[float] = Counter()
    for run in words:
        chars[round(run.size, 1)] += len(run.text.strip())
    size = chars.most_common(1)[0][0]
    baseline = max(words, key=lambda run: (round(run.size, 1) == size, len(run.text))).y
    return _Line(
        page=runs[0].page,
        x=runs[0].x,
        y=baseline,
        size=size,
        bold=all(run.bold for run in words),
        text=" ".join((marker + _joined(words, size, baseline)).split()),
        text_x=words[0].x,
        end=runs[-1].end,
    )


def _joined(runs: Sequence[TextRun], size: float, baseline: float) -> str:
    """The text of one line, with a space at every visible gap and ^ or _ before scripts."""
    pieces: list[tuple[str, str]] = []  # "^", "_" or "" for normal text, and the text
    for position, run in enumerate(runs):
        text = run.text.translate(_SYMBOLS)
        apart = position > 0 and _is_apart(runs[position - 1], run)
        mark = ""
        if position and not apart and run.size <= _SCRIPT_SIZE * size:
            shift = (run.y - baseline) / size
            mark = "^" if shift > _SCRIPT_SHIFT else "_" if shift < -_SCRIPT_SHIFT else ""
        if apart:
            text = f" {text}"
        if pieces and pieces[-1][0] == mark:
            text = pieces.pop()[1] + text
        pieces.append((mark, text))
    return "".join(script(mark, text) if mark else text for mark, text in pieces)


def _is_apart(previous: TextRun, run: TextRun) -> bool:
    end = previous.end
    if end is None:  # assume the widest letters, so that one word is never split in two
        end = previous.x + len(previous.text) * _WIDEST_CHAR * previous.size
    return run.x - end > _VISIBLE_GAP * max(previous.size, run.size)


def _without_headers_and_footers(
    lines: list[_Line], sizes: Mapping[int, tuple[float, float]]
) -> list[_Line]:
    """Drop margin lines that repeat, apart from their numbers, on every page with text.

    Lines that stand out and differ, such as "Lecture 1" and "Lecture 2", are headings and stay.
    """
    pages = {line.page for line in lines}
    if len(pages) < 2:
        return lines
    body = _body_size(lines)

    def stands_out(line: _Line) -> bool:
        return line.bold or line.size >= _HEADING_RATIO * body

    seen: dict[str, set[int]] = defaultdict(set)
    versions: dict[str, set[str]] = defaultdict(set)
    margin: dict[int, str] = {}
    for position, line in enumerate(lines):
        height = sizes.get(line.page, _A4)[1]
        if not _MARGIN_ZONE * height <= line.y <= (1 - _MARGIN_ZONE) * height:
            margin[position] = re.sub(r"\d+", "", line.text)
            seen[margin[position]].add(line.page)
            versions[margin[position]].add(line.text)
    return [
        line
        for position, line in enumerate(lines)
        if position not in margin
        or seen[margin[position]] != pages
        or (len(versions[margin[position]]) > 1 and stands_out(line))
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
            joined[-1] = replace(
                joined[-1],
                text=f"{joined[-1].text} {line.text}",
                bold=joined[-1].bold and line.bold,
            )
            previous = replace(line, text_x=previous.text_x)
        else:
            joined.append(line)
            previous = line
    return joined


def _continues(previous: _Line, line: _Line, right_margin: float) -> bool:
    """Whether `line` is the rest of `previous`: its first word didn't fit on that line."""
    if line.size != previous.size or _MARKER.match(line.text):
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


def _body_size(lines: Sequence[_Line]) -> float:
    """The font size of most of the text."""
    chars: Counter[float] = Counter()
    for line in lines:
        chars[line.size] += len(line.text)
    return max(chars, key=lambda size: (chars[size], -size)) if chars else 0.0


def _heading_levels(lines: Sequence[_Line]) -> Callable[[_Line], int | None]:
    """A function that gives a line's heading level: by size, then bold lines one level below."""
    body = _body_size(lines)
    larger = sorted({line.size for line in lines if line.size >= _HEADING_RATIO * body})[::-1]
    levels = {size: min(i, _MAX_SIZED_LEVEL) for i, size in enumerate(larger, start=1)}
    bold_level = max(levels.values(), default=0) + 1
    # Where most of the text is bold, bold says nothing about headings.
    bold_chars = sum(len(line.text) for line in lines if line.bold)
    bold_stands_out = bold_chars <= sum(len(line.text) for line in lines) / 2

    def level_of(line: _Line) -> int | None:
        if line.size in levels:
            return levels[line.size]
        titled = not line.marker and reads_as_title(line.text)
        return bold_level if line.bold and bold_stands_out and titled else None

    return level_of
