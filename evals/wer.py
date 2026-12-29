"""How close a transcript is to what was really said."""

import re
from collections.abc import Sequence

from rapidfuzz.distance import Levenshtein

_UP_TO_TWENTY = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen twenty"
)
_NUMBER_WORDS = {word: str(number) for number, word in enumerate(_UP_TO_TWENTY.split())}


def word_error_rate(reference: str, hypothesis: str) -> float:
    """Wrong, missing and extra words, as a share of the words really said.

    Case, punctuation and "sixteen" against "16" don't count as mistakes.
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
    return [_NUMBER_WORDS.get(word, word) for word in re.findall(r"[^\W_]+", plain)]
