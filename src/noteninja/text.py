"""Text normalisation that remembers where each character came from."""

import math
import re
import unicodedata
from dataclasses import dataclass

_CHAR_MAP = {
    chr(0x2018): "'",  # left single quotation mark
    chr(0x2019): "'",  # right single quotation mark
    chr(0x201C): '"',  # left double quotation mark
    chr(0x201D): '"',  # right double quotation mark
    chr(0x2013): "-",  # en dash
    chr(0x2014): "-",  # em dash
    chr(0x2212): "-",  # minus sign
}


@dataclass(frozen=True)
class NormalizedText:
    """Normalised text, plus the index of the source character behind each of its characters."""

    text: str
    offsets: tuple[int, ...]

    def to_original(self, start: int, end: int) -> tuple[int, int]:
        """Map the non-empty span [start, end) of the normalised text back to the original."""
        return self.offsets[start], self.offsets[end - 1] + 1


_LINE_BREAK = re.compile(r"\r\n|\r|\n")


def normalize(text: str) -> NormalizedText:
    """Apply NFKC and case folding, unify quotes and dashes, and collapse whitespace.

    Each source character is processed on its own, so every output character maps to exactly
    one input index.
    """
    chars: list[str] = []
    offsets: list[int] = []
    for index, source in enumerate(text):
        for folded in unicodedata.normalize("NFKC", source).casefold():
            char = _CHAR_MAP.get(folded, folded)
            if char.isspace():
                if not chars or chars[-1] == " ":
                    continue  # drop leading whitespace and collapse runs
                char = " "
            chars.append(char)
            offsets.append(index)
    if chars and chars[-1] == " ":
        chars.pop()
        offsets.pop()
    return NormalizedText("".join(chars), tuple(offsets))


def split_lines(text: str) -> list[str]:
    """Split text into lines the way editors number them: at CRLF, CR or LF only.

    Unlike `str.splitlines`, a vertical tab, form feed or Unicode line separator (soft breaks
    pasted from Word, PowerPoint or a web page) stays inside its line. A final line break does
    not start an extra empty line.
    """
    lines = _LINE_BREAK.split(text)
    if lines[-1] == "":
        lines.pop()
    return lines


def word_count(text: str) -> int:
    """Count whitespace-separated words."""
    return len(text.split())


def estimate_tokens(text: str) -> int:
    """Rough token count for budgeting: about four characters per token."""
    return math.ceil(len(text) / 4)
