from noteninja.domain import Finding, Importance, Label, Placement, TeachingPoint, Verdict
from noteninja.pipeline.rank import rank_findings, score


def finding(
    point_id: str,
    label: Label | None,
    importance: Importance = "medium",
    start: float = 0.0,
    placement: Placement = "main",
) -> Finding:
    point = TeachingPoint(
        id=point_id,
        window_id=0,
        summary="s",
        quote="a quote from the lecture",
        key_terms=("cwnd",),
        importance=importance,
        start=start,
        end=start + 1,
        quote_score=100.0,
        span=(0, 10),
    )
    verdict = (
        Verdict(
            point_id=point_id,
            label=label,
            note_lines=(),
            notes_quote=None,
            explanation="because",
            suggested_fix=None,
            fix_anchor_line=None,
        )
        if label is not None
        else None
    )
    return Finding(point=point, verdict=verdict, placement=placement, score=0, checks=())


def test_score_values() -> None:
    assert score("conflict", "high") == 9
    assert score("missed", "medium") == 4
    assert score("partial", "low") == 1
    assert score("covered", "high") == 0


def test_main_sorted_and_capped() -> None:
    ranked = rank_findings(
        [
            finding("missed-medium", "missed", "medium", start=1),
            finding("conflict-low", "conflict", "low", start=2),
            finding("missed-high", "missed", "high", start=3),
            finding("conflict-high", "conflict", "high", start=4),
        ],
        max_findings=2,
    )
    assert [(f.point.id, f.placement, f.score) for f in ranked] == [
        ("conflict-high", "main", 9),
        ("missed-high", "main", 6),
        ("missed-medium", "lower_priority", 4),
        ("conflict-low", "lower_priority", 3),
    ]


def test_ties_broken_by_time() -> None:
    ranked = rank_findings(
        [finding("later", "missed", start=20), finding("earlier", "missed", start=10)], 15
    )
    assert [f.point.id for f in ranked] == ["earlier", "later"]


def test_low_scores_go_to_lower_priority() -> None:
    [ranked] = rank_findings([finding("partial-low", "partial", "low")], max_findings=15)
    assert ranked.placement == "lower_priority"


def test_covered_and_kept_placements() -> None:
    ranked = rank_findings(
        [
            finding("covered", "covered", "high"),
            finding("check", "missed", "high", placement="worth_a_check"),
            finding("unchecked", None, placement="unchecked"),
            finding("dropped", "conflict", "high", placement="dropped"),
        ],
        15,
    )
    placements = {f.point.id: f.placement for f in ranked}
    assert placements == {
        "covered": "covered",
        "check": "worth_a_check",
        "unchecked": "unchecked",
        "dropped": "dropped",
    }


def test_output_order() -> None:
    ranked = rank_findings(
        [
            finding("dropped", "conflict", placement="dropped", start=1),
            finding("unchecked", None, placement="unchecked", start=2),
            finding("covered", "covered", start=3),
            finding("low", "partial", "low", start=4),
            finding("check", "missed", placement="worth_a_check", start=5),
            finding("main", "conflict", "high", start=6),
        ],
        15,
    )
    assert [f.placement for f in ranked] == [
        "main",
        "worth_a_check",
        "lower_priority",
        "covered",
        "unchecked",
        "dropped",
    ]
