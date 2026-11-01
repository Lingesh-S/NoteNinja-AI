"""Builders shared by several test modules."""

from collections.abc import Sequence

from noteninja.domain import Segment, Transcript


def transcript_of(
    durations: Sequence[float], texts: Sequence[str] | None = None, *, start: float = 0.0
) -> Transcript:
    """Back-to-back segments with the given durations. Text defaults to "segment <i> words"."""
    segments: list[Segment] = []
    clock = start
    for index, duration in enumerate(durations):
        text = texts[index] if texts is not None else f"segment {index} words"
        segments.append(Segment(index=index, start=clock, end=clock + duration, text=text))
        clock += duration
    return Transcript(source="test.vtt", segments=tuple(segments), sha256="0" * 64)
