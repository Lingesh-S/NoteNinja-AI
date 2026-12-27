"""Paragraph-sized pieces of notes, and how they become numbered Markdown lines."""

from collections.abc import Iterable
from dataclasses import dataclass

from noteninja.domain import NoteLine

_INDENT = "  "
_MAX_TITLE_WORDS = 12

# Word turns a typed --> into a symbol from the Wingdings font.
WINGDINGS_ARROWS = {0xE0: "->", 0xE8: "=>", 0xDF: "<-", 0xE7: "<=", 0xF3: "<=>"}


@dataclass(frozen=True)
class Block:
    """One heading, list item or paragraph of a document that isn't plain text.

    `heading` is the level from 1, `bullet` the nesting depth of a list item from 0.
    """

    text: str
    heading: int | None = None
    bullet: int | None = None
    numbered: bool = False
    page: int | None = None


class HeadingStack:
    """The chain of headings above the current line."""

    def __init__(self) -> None:
        self._stack: list[tuple[int, str]] = []

    def enter(self, level: int, title: str) -> None:
        """Open a heading, which closes every heading at its level or deeper."""
        while self._stack and self._stack[-1][0] >= level:
            self._stack.pop()
        self._stack.append((level, title))

    @property
    def path(self) -> tuple[str, ...]:
        return tuple(title for _, title in self._stack)


def reads_as_title(text: str) -> bool:
    """Whether a bold line is short enough, and unlike a sentence, to be a heading."""
    return not text.rstrip().endswith(".") and len(text.split()) <= _MAX_TITLE_WORDS


def blocks_to_lines(blocks: Iterable[Block]) -> tuple[NoteLine, ...]:
    """Write each block as one Markdown line, so every note format reads the same to the model.

    Every item of a numbered list gets "1.", which Markdown counts up itself.
    """
    lines: list[NoteLine] = []
    headings = HeadingStack()
    for block in blocks:
        text = " ".join(block.text.split())
        if not text:
            continue
        if block.heading is not None:
            headings.enter(block.heading, text)
            text = f"{'#' * block.heading} {text}"
        elif block.bullet is not None:
            text = f"{_INDENT * block.bullet}{'1.' if block.numbered else '-'} {text}"
        lines.append(
            NoteLine(number=len(lines) + 1, text=text, heading_path=headings.path, page=block.page)
        )
    return tuple(lines)
