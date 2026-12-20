"""Markdown and plain-text notes, one NoteLine per line of the file."""

import re

from noteninja.domain import NoteLine
from noteninja.text import split_lines

_HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")


def parse_note_lines(text: str, *, markdown: bool) -> tuple[NoteLine, ...]:
    """Number every line from 1 and, for Markdown, record the headings above it.

    A heading line's path includes the heading itself. Lines inside fenced code blocks never
    count as headings.
    """
    lines: list[NoteLine] = []
    stack: list[tuple[int, str]] = []
    fence: str | None = None
    for number, raw in enumerate(split_lines(text), start=1):
        if markdown:
            fence_match = _FENCE.match(raw)
            if fence_match:
                marker = fence_match.group(1)[0]
                fence = marker if fence is None else (None if marker == fence else fence)
            elif fence is None and (heading := _HEADING.match(raw)):
                level = len(heading.group(1))
                while stack and stack[-1][0] >= level:
                    stack.pop()
                stack.append((level, heading.group(2)))
        path = tuple(title for _, title in stack)
        lines.append(NoteLine(number=number, text=raw, heading_path=path))
    return tuple(lines)
