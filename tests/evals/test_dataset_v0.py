"""Integrity checks for eval dataset v0: the cases load and every label points into its lecture."""

from pathlib import Path

import pytest

from evals.dataset import EvalCase, load_dataset
from noteninja.domain import Transcript, Window
from noteninja.pipeline.verify import locate_quote
from noteninja.sources import read_lecture
from noteninja.text import word_count

V0 = Path(__file__).resolve().parents[2] / "evals" / "datasets" / "v0"
LECTURES = ("b-tree-indexes", "cpu-scheduling", "gradient-descent")
CASES = load_dataset(V0)
VARIANTS = [case for case in CASES if case.variant != "reference"]
EXPECTED_KINDS = {"omissions": ["missed"] * 4, "errors": ["conflict"] * 3}


def _case_id(case: EvalCase) -> str:
    return f"{case.lecture_id}/{case.variant}"


def _window(transcript: Transcript, start: float, end: float) -> Window:
    """The segments inside [start, end] as one window, joined the way the pipeline joins them."""
    inside = [
        index
        for index, segment in enumerate(transcript.segments)
        if segment.start >= start - 0.001 and segment.end <= end + 0.001
    ]
    texts = [transcript.segments[index].text for index in inside]
    offsets = [sum(len(text) + 1 for text in texts[:position]) for position in range(len(texts))]
    return Window(
        id=0,
        start=start,
        end=end,
        first_segment=inside[0],
        last_segment=inside[-1],
        text=" ".join(texts),
        segment_offsets=tuple(offsets),
    )


def test_all_cases_load() -> None:
    assert [(case.lecture_id, case.variant) for case in CASES] == [
        (lecture, variant)
        for lecture in LECTURES
        for variant in ("reference", "errors", "omissions")
    ]


@pytest.mark.parametrize("lecture_id", LECTURES)
def test_lecture_follows_content_rules(lecture_id: str) -> None:
    segments = read_lecture(V0 / lecture_id / "lecture.vtt").segments
    assert 1400 <= sum(word_count(segment.text) for segment in segments) <= 1800
    assert 600 <= segments[-1].end - segments[0].start <= 720
    assert all(4 <= segment.end - segment.start <= 8 for segment in segments)


@pytest.mark.parametrize("case", VARIANTS, ids=_case_id)
def test_variant_label_kinds(case: EvalCase) -> None:
    assert [label.kind for label in case.labels] == EXPECTED_KINDS[case.variant]


@pytest.mark.parametrize("case", VARIANTS, ids=_case_id)
def test_label_quotes_found_in_range(case: EvalCase) -> None:
    transcript = read_lecture(case.lecture_path)
    for label in case.labels:
        window = _window(transcript, label.start, label.end)
        match = locate_quote(label.quote, window, transcript, threshold=100)
        assert match is not None, label.quote
        assert match.score == 100
        assert (match.start, match.end) == pytest.approx((label.start, label.end))


@pytest.mark.parametrize("case", VARIANTS, ids=_case_id)
def test_variants_differ_from_reference(case: EvalCase) -> None:
    reference = case.notes_path.parents[1] / "reference.md"
    assert case.notes_path.read_text(encoding="utf-8") != reference.read_text(encoding="utf-8")
