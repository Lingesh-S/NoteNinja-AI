import pytest

from evals.dataset import EvalLabel
from evals.scoring import CaseScore, score_case, summarize
from noteninja.domain import Finding, Label, Placement, TeachingPoint, Verdict

LABEL_QUOTE = "the receiver window caps how much data can be in flight"


def finding(
    label: Label,
    start: float,
    end: float,
    *,
    quote: str = "an unrelated sentence about something else entirely",
    placement: Placement = "main",
) -> Finding:
    point = TeachingPoint(
        id=f"p{start}",
        window_id=0,
        summary="s",
        quote=quote,
        key_terms=("x",),
        importance="high",
        start=start,
        end=end,
        quote_score=100.0,
        span=(0, 10),
    )
    verdict = Verdict(
        point_id=point.id,
        label=label,
        note_lines=(),
        notes_quote=None,
        explanation="e",
        suggested_fix=None,
        fix_anchor_line=None,
    )
    return Finding(point=point, verdict=verdict, placement=placement, score=6, checks=())


def missed_label(start: float = 100.0, end: float = 110.0) -> EvalLabel:
    return EvalLabel(kind="missed", start=start, end=end, quote=LABEL_QUOTE)


def test_true_positive_same_kind() -> None:
    score = score_case([finding("missed", 101, 109)], [missed_label()])
    assert score.true_positives["missed"] == 1
    assert score.false_positives["missed"] == score.false_negatives["missed"] == 0


def test_false_positive_unmatched() -> None:
    score = score_case([finding("conflict", 500, 510)], [])
    assert score.false_positives["conflict"] == 1


def test_false_negative_unmatched_label() -> None:
    score = score_case([], [missed_label()])
    assert score.false_negatives["missed"] == 1
    assert score.wrong_kind == 0


def test_wrong_kind_counted() -> None:
    score = score_case([finding("conflict", 101, 109)], [missed_label()])
    assert score.false_negatives["missed"] == 1
    assert score.wrong_kind == 1
    assert score.false_positives["conflict"] == 1


def test_partial_near_label_counts_as_wrong_kind() -> None:
    score = score_case([finding("partial", 101, 109)], [missed_label()])
    assert score.wrong_kind == 1
    assert score.false_positives == {"missed": 0, "conflict": 0}  # partials aren't scored


def test_worth_a_check_ignored() -> None:
    score = score_case([finding("missed", 101, 109, placement="worth_a_check")], [missed_label()])
    assert score.true_positives["missed"] == 0
    assert score.false_negatives["missed"] == 1


def test_tolerance_boundary() -> None:
    assert score_case([finding("missed", 125, 130)], [missed_label()]).true_positives["missed"] == 1
    assert score_case([finding("missed", 126, 130)], [missed_label()]).true_positives["missed"] == 0


def test_quote_similarity_fallback() -> None:
    far_but_same_quote = finding("missed", 900, 905, quote="The receiver window caps how much data")
    score = score_case([far_but_same_quote], [missed_label()])
    assert score.true_positives["missed"] == 1


def test_one_finding_matches_one_label() -> None:
    labels = [missed_label(100, 110), missed_label(105, 115)]
    score = score_case([finding("missed", 101, 109)], labels)
    assert score.true_positives["missed"] == 1
    assert score.false_negatives["missed"] == 1


def test_summarize_precision_recall() -> None:
    scores = [
        CaseScore(
            true_positives={"missed": 3, "conflict": 0},
            false_positives={"missed": 1, "conflict": 0},
            false_negatives={"missed": 1, "conflict": 0},
        ),
        CaseScore(
            true_positives={"missed": 0, "conflict": 1},
            false_positives={"missed": 0, "conflict": 1},
            false_negatives={"missed": 0, "conflict": 1},
        ),
    ]
    metrics = summarize(scores)
    assert metrics.precision["missed"] == pytest.approx(0.75)
    assert metrics.recall["missed"] == pytest.approx(0.75)
    assert metrics.precision["conflict"] == pytest.approx(0.5)
    assert metrics.precision["all"] == pytest.approx(4 / 6)
    assert metrics.f1["missed"] == pytest.approx(0.75)


def test_summarize_without_findings() -> None:
    metrics = summarize([CaseScore()])
    assert metrics.precision["missed"] is None
    assert metrics.recall["missed"] is None
    assert metrics.f1["missed"] is None
