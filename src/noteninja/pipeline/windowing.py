"""Splitting a transcript into overlapping time windows for the model."""

from noteninja.domain import Transcript, Window


def make_windows(
    transcript: Transcript, window_seconds: float, overlap_seconds: float
) -> tuple[Window, ...]:
    """Group segments into windows of about `window_seconds` that overlap by `overlap_seconds`.

    Windows end on segment boundaries. A final window shorter than a third of the target is
    merged into the one before it.
    """
    segs = transcript.segments
    count = len(segs)
    spans: list[tuple[int, int]] = []
    first = 0
    while first < count:
        last = first
        while last + 1 < count and segs[last + 1].end - segs[first].start <= window_seconds:
            last += 1
        spans.append((first, last))
        if last == count - 1:
            break
        threshold = segs[last].end - overlap_seconds
        following = next(
            (k for k in range(first + 1, last + 2) if segs[k].start >= threshold), last + 1
        )
        first = max(first + 1, following)

    if len(spans) > 1:
        tail_first, tail_last = spans[-1]
        if segs[tail_last].end - segs[tail_first].start < window_seconds / 3:
            spans[-2] = (spans[-2][0], tail_last)
            spans.pop()

    return tuple(
        _build(window_id, transcript, first, last) for window_id, (first, last) in enumerate(spans)
    )


def _build(window_id: int, transcript: Transcript, first: int, last: int) -> Window:
    texts = [segment.text for segment in transcript.segments[first : last + 1]]
    offsets: list[int] = []
    position = 0
    for text in texts:
        offsets.append(position)
        position += len(text) + 1
    return Window(
        id=window_id,
        start=transcript.segments[first].start,
        end=transcript.segments[last].end,
        first_segment=first,
        last_segment=last,
        text=" ".join(texts),
        segment_offsets=tuple(offsets),
    )
