"""Saying where a note is, in terms its reader can use.

Text files have line numbers. A PDF has pages, and a Word file has neither, so there the heading
above the note is the best pointer.
"""

from collections.abc import Sequence

from noteninja.domain import Notes


def place(notes: Notes, number: int) -> str:
    """Such as "line 29", "page 2" or 'under "Detecting loss"'."""
    line = notes.lines[number - 1]
    if line.page is not None:
        return f"page {line.page}"
    if notes.numbering == "paragraph":
        return f'under "{line.heading_path[-1]}"' if line.heading_path else f"paragraph {number}"
    return f"line {number}"


def places(notes: Notes, numbers: Sequence[int]) -> str:
    """Such as "on line 7", "on lines 7, 12" or 'under "Loss"', each place once."""
    unique = list(dict.fromkeys(place(notes, number) for number in numbers))
    kinds = {name.split(" ", 1)[0] for name in unique}
    if len(kinds) == 1 and (kind := kinds.pop()) in ("line", "page"):
        values = ", ".join(name.split(" ", 1)[1] for name in unique)
        return f"on {kind if len(unique) == 1 else kind + 's'} {values}"
    return ", ".join(f"in {name}" if name.startswith("paragraph") else name for name in unique)
