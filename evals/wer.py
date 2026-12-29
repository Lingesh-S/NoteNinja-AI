"""How close a transcript is to what was really said."""

import re
from collections.abc import Sequence

from rapidfuzz.distance import Levenshtein

_UP_TO_NINETEEN = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen"
)
_FROM_TWENTY = "twenty thirty forty fifty sixty seventy eighty ninety"
_UNITS = _UP_TO_NINETEEN.split()
_TENS = _FROM_TWENTY.split()
_SCALES = ((1_000_000, "million"), (1000, "thousand"), (100, "hundred"))
_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def word_error_rate(reference: str, hypothesis: str) -> float:
    """Wrong, missing and extra words, as a share of the words really said.

    Case, punctuation and "twenty five" against "25" don't count as mistakes.
    """
    expected = _words(reference)
    if not expected:
        raise ValueError("the reference has no words")
    return Levenshtein.distance(expected, _words(hypothesis)) / len(expected)


def term_recall(terms: Sequence[str], reference: str, hypothesis: str) -> tuple[int, int]:
    """How often course terms were written correctly, and how often they were said."""
    right = said = 0
    for term in terms:
        expected = _count(term, reference)
        said += expected
        right += min(expected, _count(term, hypothesis))
    return right, said


def _count(term: str, text: str) -> int:
    phrase = " ".join(_words(term))
    return len(re.findall(rf"(?<!\S){re.escape(phrase)}(?!\S)", " ".join(_words(text))))


def _words(text: str) -> list[str]:
    plain = re.sub(r"['\u2019]", "", text.casefold())
    plain = re.sub(r"(?<=\d),(?=\d{3})", "", plain).replace("%", " percent ")
    return re.findall(r"[^\W_]+", _NUMBER.sub(lambda match: f" {_spoken(match[0])} ", plain))


def _spoken(number: str) -> str:
    """A number as it is said: "0.01" gives "zero point zero one"."""
    whole, _, decimals = number.partition(".")
    words = _whole_number(int(whole))
    if decimals:
        words += ["point", *(_UNITS[int(digit)] for digit in decimals)]
    return " ".join(words)


def _whole_number(number: int) -> list[str]:
    for size, name in _SCALES:
        if number >= size:
            rest = number % size
            return [*_whole_number(number // size), name, *(_whole_number(rest) if rest else [])]
    if number < len(_UNITS):
        return [_UNITS[number]]
    return [_TENS[number // 10 - 2], *([_UNITS[number % 10]] if number % 10 else [])]
