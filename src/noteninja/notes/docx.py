"""Word documents (.docx), including Google Docs and OneNote exports.

The document's XML is read directly. python-docx opens the file, but its paragraph text leaves
out equations, tracked insertions, text boxes and content controls, and notes missing from the
review would be reported as gaps.
"""

import io
import re
from collections.abc import Iterator, Set
from dataclasses import replace
from typing import Any

import docx
from docx.document import Document

from noteninja.errors import InputError
from noteninja.notes.blocks import WINGDINGS_ARROWS, Block, reads_as_title

# lxml elements, which have no type information.
type _Element = Any

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
_MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"

# Deleted or moved text, and the copy of each text box kept for old versions of Word.
_SKIPPED = {f"{_W}del", f"{_W}moveFrom", f"{_MC}Fallback"}
# A paragraph holds its text boxes; their paragraphs are read as paragraphs of their own.
_NESTED = {f"{_W}txbxContent"}
_SPACES = {f"{_W}tab", f"{_W}br", f"{_W}cr"}
_PICTURES = {"pic", "imagedata", "contentPart", "chart", "relIds"}  # contentPart is ink
_PROPERTIES = {f"{_W}pPr", f"{_W}rPr"}

_HEADING = re.compile(r"^heading (\d)$")
_LIST_DEPTH = re.compile(r"^list (?:bullet|number) (\d)$")
_CONTENTS = re.compile(r"^toc (?:\d|heading)$")
_BODY_TEXT_LEVEL = 9
_MAX_HEADING = 6
_BOLD_LINE = 0  # stands in for the level of a bold line until the whole document is read
_OFF = {"0", "false", "off"}
_SIMPLE_TERM = re.compile(r"^\w*$")


def parse_docx(data: bytes, *, name: str) -> tuple[tuple[Block, ...], tuple[str, ...]]:
    """Return the document's headings, list items and paragraphs, and what couldn't be read."""
    try:
        document = docx.Document(io.BytesIO(data))
        body: _Element = document.element.body
        styles = _Styles(document)
        bold_level = _bold_heading_level(body, styles)
    except Exception as error:  # a damaged file can fail anywhere in the zip and XML libraries
        raise InputError(
            f"{name} isn't a Word file NoteNinja can open. If it has a password, remove it; "
            "if it's an old .doc file, save it as .docx."
        ) from error

    blocks = tuple(
        replace(block, heading=bold_level) if block.heading == _BOLD_LINE else block
        for block in _blocks(body, styles)
    )
    counts = {"image": _count(body, _PICTURES), "footnote": _count(body, {"footnoteReference"})}
    unread = tuple(f"{n} {noun}{'' if n == 1 else 's'}" for noun, n in counts.items() if n)
    if counts["image"] and not any(block.text.strip() for block in blocks):
        raise InputError(
            f"{name} has no typed text, only {unread[0]}. "
            "NoteNinja can't read pictures or handwriting yet."
        )
    return blocks, unread


class _Styles:
    """What the document's named styles say about headings and lists."""

    def __init__(self, document: Document) -> None:
        self._styles: dict[str, _Element] = {
            style.get(f"{_W}styleId"): style
            for style in document.styles.element.iterchildren(f"{_W}style")
        }
        self._formats = _number_formats(document)

    def heading_level(self, paragraph: _Element) -> int | None:
        """1 for a title or "Heading 1", also through styles based on them, else None."""
        for holder in self._chain(paragraph):
            level = _value(holder, "pPr", "outlineLvl")
            if level is not None:
                number = int(level)
                return None if number >= _BODY_TEXT_LEVEL else min(number + 1, _MAX_HEADING)
            name = _style_name(holder)
            if name == "title":
                return 1
            if match := _HEADING.match(name):
                return min(int(match.group(1)), _MAX_HEADING)
        return None

    def list_item(self, paragraph: _Element) -> tuple[int, bool] | None:
        """The depth of a list item and whether it is numbered, or None outside a list."""
        level: str | None = None
        for holder in self._chain(paragraph):
            level = level or _value(holder, "pPr", "numPr", "ilvl")
            number = _value(holder, "pPr", "numPr", "numId")
            if number is None:
                continue
            if number == "0":  # the list was switched off for this paragraph or style
                return None
            depth = int(level or 0)
            style_depth = _LIST_DEPTH.match(_style_name(holder))
            if style_depth:  # "List Bullet 2" is indented by its style, not by a list level
                depth = max(depth, int(style_depth.group(1)) - 1)
            return depth, self._formats.get((number, level or "0"), "bullet") != "bullet"
        return None

    def is_bold(self, paragraph: _Element) -> bool:
        """Whether all of a paragraph's own text is bold, by itself or through its style."""
        styles = (holder for holder in self._chain(paragraph) if holder is not paragraph)
        inherited = next(
            (setting for style in styles if (setting := _bold_setting(style)) is not None), False
        )
        settings = [
            inherited if (setting := _bold_setting(run)) is None else setting
            for run in _runs(paragraph)
            if _text(run).strip()
        ]
        return bool(settings) and all(settings)

    def is_contents_entry(self, paragraph: _Element) -> bool:
        """Whether this is a line of the table of contents, which only repeats headings."""
        return any(_CONTENTS.match(_style_name(holder)) for holder in self._chain(paragraph))

    def _chain(self, paragraph: _Element) -> Iterator[_Element]:
        """The paragraph itself, then its style and every style that one is based on."""
        yield paragraph
        style_id = _value(paragraph, "pPr", "pStyle")
        seen: set[str] = set()
        while style_id is not None and style_id not in seen and style_id in self._styles:
            seen.add(style_id)
            style = self._styles[style_id]
            yield style
            style_id = _value(style, "basedOn")


def _number_formats(document: Document) -> dict[tuple[str, str], str]:
    """The format, such as "bullet" or "decimal", of each (list number, level)."""
    try:
        numbering: _Element = document.part.numbering_part.element
    except KeyError, NotImplementedError:  # the document has no lists
        return {}
    levels = {
        definition.get(f"{_W}abstractNumId"): {
            level.get(f"{_W}ilvl"): _value(level, "numFmt") or "bullet"
            for level in definition.iterchildren(f"{_W}lvl")
        }
        for definition in numbering.iterchildren(f"{_W}abstractNum")
    }
    return {
        (number.get(f"{_W}numId"), level): number_format
        for number in numbering.iterchildren(f"{_W}num")
        for level, number_format in levels.get(_value(number, "abstractNumId"), {}).items()
    }


def _value(element: _Element, *path: str) -> str | None:
    """The w:val of a descendant, such as ("pPr", "numPr", "ilvl")."""
    found = element.find("/".join(f"{_W}{tag}" for tag in path))
    return None if found is None else found.get(f"{_W}val")


def _bold_setting(holder: _Element) -> bool | None:
    """Whether a run or style turns bold on or off, or None when it says nothing."""
    bold = holder.find(f"{_W}rPr/{_W}b")
    return None if bold is None else bold.get(f"{_W}val") not in _OFF


def _bold_heading_level(body: _Element, styles: _Styles) -> int | None:
    """The level of bold lines that serve as headings: one below the deepest real heading.

    None where most of the text is bold, since bold then says nothing about headings.
    """
    deepest = bold = total = 0
    for paragraph in body.iter(f"{_W}p"):
        length = len(_text(paragraph).strip())
        total += length
        if (level := styles.heading_level(paragraph)) is not None:
            deepest = max(deepest, level if length else 0)
        elif styles.is_bold(paragraph):
            bold += length
    return min(deepest + 1, _MAX_HEADING) if bold <= total / 2 else None


def _style_name(holder: _Element) -> str:
    """A style's name in lower case. Built-in names are English in every version of Word."""
    return (_value(holder, "name") or "").lower() if holder.tag == f"{_W}style" else ""


def _blocks(container: _Element, styles: _Styles) -> Iterator[Block]:
    for child in container.iterchildren("*"):
        if child.tag in _SKIPPED:
            continue
        if child.tag == f"{_W}p":
            yield from _paragraph(child, styles)
        elif child.tag == f"{_W}tr":
            yield from _table_row(child, styles)
        else:
            yield from _blocks(child, styles)


def _paragraph(paragraph: _Element, styles: _Styles) -> Iterator[Block]:
    if styles.is_contents_entry(paragraph):
        return
    text = _text(paragraph)
    if text.strip():
        heading = styles.heading_level(paragraph)
        item = styles.list_item(paragraph) if heading is None else None
        if heading is None and item is None and reads_as_title(text) and styles.is_bold(paragraph):
            heading = _BOLD_LINE
        yield Block(
            text,
            heading=heading,
            bullet=item[0] if item else None,
            numbered=bool(item and item[1]),
        )
    for box in _text_boxes(paragraph):
        yield from _blocks(box, styles)


def _table_row(row: _Element, styles: _Styles) -> Iterator[Block]:
    """One line per row, unless a cell holds several paragraphs: then the table is a layout."""
    cells = [tuple(_blocks(cell, styles)) for cell in row.iter(f"{_W}tc") if _row_of(cell) is row]
    if any(len(cell) > 1 for cell in cells):
        for cell in cells:
            yield from cell
    elif any(cells):
        yield Block(" | ".join(cell[0].text.strip() if cell else "" for cell in cells))


def _row_of(cell: _Element) -> _Element:
    return next(cell.iterancestors(f"{_W}tr"))


def _text_boxes(element: _Element) -> Iterator[_Element]:
    for child in element.iterchildren("*"):
        if child.tag in _NESTED:
            yield child
        elif child.tag not in _SKIPPED:
            yield from _text_boxes(child)


def _runs(element: _Element) -> Iterator[_Element]:
    for child in element.iterchildren("*"):
        if child.tag == f"{_W}r":
            yield child
        elif child.tag not in _SKIPPED:
            yield from _runs(child)


def _text(element: _Element) -> str:
    """All the text in an element, in order, with equations written on one line."""
    tag = element.tag
    if tag in _SKIPPED or tag in _NESTED or tag in _PROPERTIES:
        return ""
    if tag in (f"{_W}t", f"{_M}t"):
        return element.text or ""
    if tag in _SPACES:
        return " "
    if tag == f"{_W}noBreakHyphen":
        return "-"
    if tag == f"{_W}sym":
        return _symbol(element)
    if tag.startswith(_M) and (equation := _equation(element)) is not None:
        return equation
    return "".join(_text(child) for child in element.iterchildren("*"))


def _symbol(element: _Element) -> str:
    if (element.get(f"{_W}font") or "").lower() != "wingdings":
        return " "
    # Word stores symbol fonts at F000 and up.
    return WINGDINGS_ARROWS.get(int(element.get(f"{_W}char") or "0", 16) & 0xFF, " ")


def _equation(element: _Element) -> str | None:
    """A fraction, power, index or root on one line, or None for any other structure."""

    def part(tag: str) -> str:
        found = element.find(f"{_M}{tag}")
        text = "" if found is None else _text(found)
        return text if _SIMPLE_TERM.match(text) else f"({text})"

    match element.tag.removeprefix(_M):
        case "f":
            return f"{part('num')}/{part('den')}"
        case "sSup":
            return f"{part('e')}^{part('sup')}"
        case "sSub":
            return f"{part('e')}_{part('sub')}"
        case "sSubSup":
            return f"{part('e')}_{part('sub')}^{part('sup')}"
        case "rad":
            return f"sqrt({part('e').removeprefix('(').removesuffix(')')})"
        case _:
            return None


def _count(element: _Element, names: Set[str]) -> int:
    """How many elements have one of these names, leaving out skipped parts."""
    count = 0
    for child in element.iterchildren("*"):
        if child.tag in _SKIPPED:
            continue
        if child.tag.rpartition("}")[2] in names:
            count += 1
        else:
            count += _count(child, names)
    return count
