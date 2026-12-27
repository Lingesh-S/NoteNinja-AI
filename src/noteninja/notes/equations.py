"""Equations, powers and indices written on one line, as in x_i^2 or (a+b)/2."""

import re
import unicodedata
from collections.abc import Callable
from typing import Any

# lxml elements, which have no type information.
type _Element = Any

_M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
_SIMPLE_TERM = re.compile(r"^\w*$")
_ORDINAL_ENDINGS = {"st", "nd", "rd", "th"}
_ACCENTS = {
    "\N{COMBINING CIRCUMFLEX ACCENT}": "hat",
    "\N{COMBINING OVERLINE}": "bar",
    "\N{COMBINING MACRON}": "bar",
    "\N{COMBINING TILDE}": "tilde",
    "\N{COMBINING RIGHT ARROW ABOVE}": "vec",
    "\N{COMBINING DOT ABOVE}": "dot",
    "\N{COMBINING DIAERESIS}": "ddot",
}


def script(mark: str, text: str) -> str:
    """Raised ("^") or lowered ("_") text, except in 1st or 4th, which mean the same without."""
    core = text.strip()
    if not core or (mark == "^" and core.lower() in _ORDINAL_ENDINGS):
        return text
    before, after = text.split(core, 1)
    return f"{before}{mark}{_grouped(core)}{after}"


def equation(element: _Element, read: Callable[[_Element], str]) -> str | None:
    """One Word equation structure on one line, or None if its parts simply follow each other.

    `read` gives the text of an element inside it.
    """

    def part(tag: str) -> str:
        found = element.find(f"{_M}{tag}")
        return "" if found is None else read(found).strip()

    def parts(tag: str) -> list[str]:
        return [read(child).strip() for child in element.iterchildren(f"{_M}{tag}")]

    def setting(tag: str, default: str) -> str:
        found = element.find(f"{_M}{element.tag.removeprefix(_M)}Pr/{_M}{tag}")
        return default if found is None else found.get(f"{_M}val") or ""

    below, above = script("_", part("sub")), script("^", part("sup"))
    match element.tag.removeprefix(_M):
        case "f":
            return f"{_grouped(part('num'))}/{_grouped(part('den'))}"
        case "sSup" | "sSub" | "sSubSup":
            return f"{_grouped(part('e'))}{below}{above}"
        case "sPre":
            return f"{below}{above}{part('e')}"
        case "rad":
            root = f"root_{_grouped(part('deg'))}" if part("deg") else "sqrt"
            return root + _bracketed(part("e"))
        case "d":
            inside = setting("sepChr", "|").join(parts("e"))
            return f"{setting('begChr', '(')}{inside}{setting('endChr', ')')}"
        case "nary":
            sign = setting("chr", "\N{INTEGRAL}")
            return f"{sign}{below}{above} {part('e')}"
        case "func":
            return f"{part('fName')} {part('e')}"
        case "limLow":
            return part("e") + script("_", part("lim"))
        case "limUpp":
            return part("e") + script("^", part("lim"))
        case "bar":
            return ("bar" if setting("pos", "bot") == "top" else "underline") + _bracketed(
                part("e")
            )
        case "acc":
            accent = setting("chr", "\N{COMBINING CIRCUMFLEX ACCENT}")
            name = _ACCENTS.get(accent) or unicodedata.name(accent[:1], "accent").lower()
            return name + _bracketed(part("e"))
        case "m":
            rows = element.iterchildren(f"{_M}mr")
            return f"[{'; '.join(', '.join(read(cell).strip() for cell in row) for row in rows)}]"
        case "eqArr":
            return "; ".join(parts("e"))
        case _:
            return None


def _grouped(text: str) -> str:
    """The text, in brackets unless it is a single term."""
    return text if _SIMPLE_TERM.match(text) else _bracketed(text)


def _bracketed(text: str) -> str:
    """The text in one pair of brackets, without doubling a pair that is already there."""
    depth = 0
    for position, char in enumerate(text):
        depth += (char == "(") - (char == ")")
        if depth == 0:
            return text if position and position == len(text) - 1 else f"({text})"
    return f"({text})"
