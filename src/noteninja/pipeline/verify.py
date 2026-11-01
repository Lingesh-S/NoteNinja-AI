"""Checking model output against the source text, with plain code and no model."""

import bisect
from collections.abc import Sequence
from dataclasses import dataclass

from rapidfuzz import fuzz

from noteninja.domain import TeachingPoint, Transcript, Window
from noteninja.text import normalize, word_count

MIN_QUOTE_WORDS = 4
_IMPORTANCE_RANK = {"high": 3, "medium": 2, "low": 1}
_SUMMARY_SIMILARITY = 85
_MIN_OVERLAP_SHARE = 0.5


@dataclass(frozen=True)
class QuoteMatch:
    """Where a quote was found: its similarity score and the times of the segments it covers."""

    score: float
    start: float
    end: float


def locate_quote(
    quote: str, window: Window, transcript: Transcript, threshold: int
) -> QuoteMatch | None:
    """Find a quote in its window. The timestamps come from the matched text, not the model."""
    if word_count(quote) < MIN_QUOTE_WORDS:
        return None
    wanted = normalize(quote)
    haystack = normalize(window.text)
    position = haystack.text.find(wanted.text)
    if position >= 0:
        span = (position, position + len(wanted.text))
        score = 100.0
    else:
        alignment = fuzz.partial_ratio_alignment(wanted.text, haystack.text, score_cutoff=threshold)
        if alignment is None or alignment.dest_end <= alignment.dest_start:
            return None
        span = (alignment.dest_start, alignment.dest_end)
        score = alignment.score
    start_char, end_char = haystack.to_original(*span)
    first = bisect.bisect_right(window.segment_offsets, start_char) - 1
    last = bisect.bisect_right(window.segment_offsets, end_char - 1) - 1
    segments = transcript.segments
    return QuoteMatch(
        score=score,
        start=segments[window.first_segment + first].start,
        end=segments[window.first_segment + last].end,
    )


def dedupe_points(
    points: Sequence[TeachingPoint], overlap_seconds: float
) -> tuple[tuple[TeachingPoint, ...], int]:
    """Remove duplicates from overlapping windows. Returns the kept points and how many went.

    Higher importance wins, then the longer quote, then the earlier point.
    """
    ranked = sorted(points, key=lambda p: (-_IMPORTANCE_RANK[p.importance], -len(p.quote), p.start))
    kept: list[TeachingPoint] = []
    for candidate in ranked:
        if not any(_are_duplicates(candidate, other, overlap_seconds) for other in kept):
            kept.append(candidate)
    kept.sort(key=lambda p: (p.start, p.end))
    return tuple(kept), len(points) - len(kept)


def _are_duplicates(a: TeachingPoint, b: TeachingPoint, overlap_seconds: float) -> bool:
    shorter = min(a.end - a.start, b.end - b.start)
    overlap = min(a.end, b.end) - max(a.start, b.start)
    if overlap > _MIN_OVERLAP_SHARE * max(shorter, 0.0):
        return True
    similarity = fuzz.token_set_ratio(normalize(a.summary).text, normalize(b.summary).text)
    return similarity >= _SUMMARY_SIMILARITY and abs(a.start - b.start) <= overlap_seconds
