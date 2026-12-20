from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from noteninja.domain import (
    CheckResult,
    Finding,
    ModelInfo,
    NoteLine,
    Notes,
    Review,
    ReviewMeta,
    ReviewStats,
    Segment,
    TeachingPoint,
    Transcript,
    Verdict,
)


def seg(index: int, start: float, end: float, text: str = "some words") -> Segment:
    return Segment(index=index, start=start, end=end, text=text)


def line(number: int, text: str = "a note") -> NoteLine:
    return NoteLine(number=number, text=text, heading_path=())


def test_segment_rejects_end_before_start() -> None:
    with pytest.raises(ValidationError):
        seg(0, 5.0, 4.0)


def test_segment_rejects_negative_start() -> None:
    with pytest.raises(ValidationError):
        seg(0, -1.0, 4.0)


def test_segment_rejects_blank_text() -> None:
    with pytest.raises(ValidationError):
        seg(0, 0.0, 1.0, text="   ")


def test_transcript_requires_segments_sorted_and_indexed() -> None:
    with pytest.raises(ValidationError):
        Transcript(source="l.vtt", segments=(seg(0, 0, 1), seg(2, 1, 2)), sha256="x")
    with pytest.raises(ValidationError):
        Transcript(source="l.vtt", segments=(seg(0, 5, 6), seg(1, 1, 2)), sha256="x")


def test_transcript_rejects_empty() -> None:
    with pytest.raises(ValidationError):
        Transcript(source="l.vtt", segments=(), sha256="x")


def test_notes_line_numbers_are_consecutive_from_one() -> None:
    Notes(source="n.md", lines=(line(1), line(2)), sha256="x")
    with pytest.raises(ValidationError):
        Notes(source="n.md", lines=(line(1), line(3)), sha256="x")
    with pytest.raises(ValidationError):
        Notes(source="n.md", lines=(line(2), line(3)), sha256="x")


def test_models_are_frozen() -> None:
    segment = seg(0, 0.0, 1.0)
    with pytest.raises(ValidationError):
        segment.text = "changed"  # type: ignore[misc]


def test_review_json_round_trip() -> None:
    point = TeachingPoint(
        id="w0-p0",
        window_id=0,
        summary="Timeout resets cwnd to one segment",
        quote="on a timeout cwnd drops back to one segment",
        key_terms=("timeout", "cwnd"),
        importance="high",
        start=1421.0,
        end=1438.5,
        quote_score=100.0,
        span=(0, 10),
    )
    verdict = Verdict(
        point_id="w0-p0",
        label="conflict",
        note_lines=(42,),
        notes_quote="timeout -> cwnd halves",
        explanation="The notes say cwnd halves on a timeout.",
        suggested_fix="timeout -> cwnd = 1 MSS",
        fix_anchor_line=42,
    )
    review = Review(
        meta=ReviewMeta(
            noteninja_version="0.1.0",
            created_at=datetime(2026, 11, 1, 10, 0, tzinfo=UTC),
            lecture="lecture.vtt",
            notes="notes.md",
            lecture_sha256="a" * 64,
            notes_sha256="b" * 64,
            model=ModelInfo(name="qwen3.5:4b", digest="d8b0f5e9760c", context_tokens=16384),
            prompts={"extract": "extract.v1", "compare": "compare.v1"},
            settings={"seed": 7, "model": "qwen3.5:4b"},
            timings={"extract": 12.5},
        ),
        notes=Notes(source="notes.md", lines=(line(1, "timeout -> cwnd halves"),), sha256="b" * 64),
        findings=(
            Finding(
                point=point,
                verdict=verdict,
                placement="main",
                score=9,
                checks=(CheckResult(name="lines_exist", passed=True),),
            ),
        ),
        stats=ReviewStats(
            points_extracted=3,
            points_kept=1,
            duplicates_removed=1,
            dropped={"quote_not_found": 1},
            labels={"conflict": 1},
            unjudged=(),
            failed_windows=(1,),
            failed_batches=(),
            failed_ranges=((240.0, 480.0),),
        ),
    )
    restored = Review.model_validate_json(review.model_dump_json())
    assert restored == review
    assert restored.schema_version == 1
