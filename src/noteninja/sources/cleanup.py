"""Turning raw caption cues into clean, well-sized segments."""

import math
from collections.abc import Sequence

from noteninja.domain import Segment

MAX_SEGMENT_SECONDS = 60.0
MAX_SEGMENT_WORDS = 120
SPLIT_CHUNK_WORDS = 40
_MIN_ROLLUP_WORDS = 2


def clean_segments(raw: Sequence[tuple[float, float, str]]) -> tuple[Segment, ...]:
    """Drop empty cues, remove roll-up repeats, clip overlaps and split very long cues."""
    cues: list[tuple[float, float, list[str]]] = []
    previous_words: list[str] = []
    for start, end, text in raw:
        words = text.split()
        if not words:
            continue
        repeated = _rollup_overlap(previous_words, words)
        previous_words = words
        words = words[repeated:]
        if not words:
            if cues:
                last_start, last_end, last_words = cues[-1]
                cues[-1] = (last_start, max(last_end, end), last_words)
            continue
        if cues and start < cues[-1][1]:
            last_start, _, last_words = cues[-1]
            cues[-1] = (last_start, start, last_words)
        cues.append((start, end, words))

    pieces = [piece for cue in cues for piece in _split(*cue)]
    return tuple(
        Segment(index=index, start=start, end=end, text=" ".join(words))
        for index, (start, end, words) in enumerate(pieces)
    )


def _rollup_overlap(previous: list[str], current: list[str]) -> int:
    """Length of the longest run (at least two words) that ends `previous` and starts `current`."""
    before = [word.casefold() for word in previous]
    after = [word.casefold() for word in current]
    for size in range(min(len(before), len(after)), _MIN_ROLLUP_WORDS - 1, -1):
        if before[-size:] == after[:size]:
            return size
    return 0


def _split(start: float, end: float, words: list[str]) -> list[tuple[float, float, list[str]]]:
    """Split a long cue into even chunks, interpolating times by word position."""
    duration = end - start
    count = len(words)
    if duration <= MAX_SEGMENT_SECONDS and count <= MAX_SEGMENT_WORDS:
        return [(start, end, words)]
    chunks = max(math.ceil(count / SPLIT_CHUNK_WORDS), math.ceil(duration / MAX_SEGMENT_SECONDS))
    chunks = min(chunks, count)
    bounds = [round(i * count / chunks) for i in range(chunks + 1)]
    return [
        (
            start + duration * bounds[i] / count,
            start + duration * bounds[i + 1] / count,
            words[bounds[i] : bounds[i + 1]],
        )
        for i in range(chunks)
    ]
