"""Builders shared by several test modules."""

from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel

from noteninja.domain import Segment, Transcript
from noteninja.llm.client import GenerationRequest
from noteninja.llm.fake import FakeLLMClient
from noteninja.llm.schemas import ComparisonResult, ExtractedPoint, ExtractionResult, ModelVerdict

REVIEW_FIXTURES = Path(__file__).parent / "fixtures" / "review"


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


# What a model might say about fixtures/review/lecture.vtt and notes.md. It plants one conflict,
# one miss, one covered point, one paraphrased quote (dropped at extraction) and one point that
# the comparison step never judges.
PLANTED_POINTS = [
    ExtractedPoint(
        summary="Slow start doubles the window every round trip",
        quote="In slow start the congestion window doubles every round trip.",
        key_terms=["slow start", "doubles"],
        importance="medium",
    ),
    ExtractedPoint(
        summary="A timeout resets the window to one segment",
        quote="On a timeout the congestion window drops back to one segment.",
        key_terms=["timeout", "one segment"],
        importance="high",
    ),
    ExtractedPoint(
        summary="Three duplicate ACKs trigger fast retransmit",
        quote="Three duplicate acknowledgements trigger a fast retransmit.",
        key_terms=["fast retransmit", "duplicate acknowledgements"],
        importance="high",
    ),
    ExtractedPoint(
        summary="The sender waits for permission",
        quote="the sender always waits for the receiver to say yes before sending",
        key_terms=["permission"],
        importance="low",
    ),
    ExtractedPoint(
        summary="The receiver window caps the data in flight",
        quote="The receiver window caps how much data can be in flight.",
        key_terms=["receiver window"],
        importance="medium",
    ),
]

PLANTED_VERDICTS = [
    ModelVerdict(
        point_id="w0-p0",
        label="covered",
        note_lines=[4],
        notes_quote="window doubles every round trip",
        explanation="The notes record the doubling.",
        suggested_fix=None,
        fix_anchor_line=None,
    ),
    ModelVerdict(
        point_id="w0-p1",
        label="conflict",
        note_lines=[7],
        notes_quote="timeout -> window halves",
        explanation="The notes say the window halves; the lecture says it drops to one segment.",
        suggested_fix="timeout -> window drops to 1 segment, back to slow start",
        fix_anchor_line=7,
    ),
    ModelVerdict(
        point_id="w0-p2",
        label="missed",
        note_lines=[],
        notes_quote=None,
        explanation="The notes don't mention fast retransmit.",
        suggested_fix="3 duplicate ACKs -> fast retransmit",
        fix_anchor_line=7,
    ),
]


def planted_responder(request: GenerationRequest, schema: type[BaseModel]) -> BaseModel:
    if schema is ExtractionResult:
        return ExtractionResult(points=PLANTED_POINTS)
    return ComparisonResult(verdicts=PLANTED_VERDICTS)


def planted_client() -> FakeLLMClient:
    return FakeLLMClient(planted_responder)
