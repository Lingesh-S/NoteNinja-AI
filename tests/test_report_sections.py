"""Report sections the golden file doesn't reach, built as variants of the planted review."""

from pathlib import Path

import pytest
from helpers import REVIEW_FIXTURES, planted_client

from noteninja.cache import Cache
from noteninja.config import Settings
from noteninja.domain import CheckResult, Finding, Review
from noteninja.pipeline.review import run_review
from noteninja.report import render_markdown


@pytest.fixture
def planted(clean_env: None, tmp_path: Path) -> Review:
    return run_review(
        REVIEW_FIXTURES / "lecture.vtt",
        REVIEW_FIXTURES / "notes.md",
        planted_client(),
        Cache(tmp_path),
        Settings(cache_dir=tmp_path),
    )


def by_id(review: Review, point_id: str) -> Finding:
    return next(f for f in review.findings if f.point.id == point_id)


def with_findings(review: Review, *findings: Finding) -> Review:
    return review.model_copy(update={"findings": findings})


def test_worth_a_check_names_the_lines(planted: Review) -> None:
    missed = by_id(planted, "w0-p2")
    flagged = missed.model_copy(
        update={
            "placement": "worth_a_check",
            "checks": (
                CheckResult(
                    name="absence_check", passed=False, detail="key terms appear on line 4"
                ),
            ),
        }
    )
    text = render_markdown(with_findings(planted, flagged))
    assert "## Worth a check" in text
    assert "- Your notes: key terms appear on line 4; check whether they cover this point" in text
    assert "## Main findings" not in text


def test_lower_priority_section(planted: Review) -> None:
    covered = by_id(planted, "w0-p0")
    assert covered.verdict is not None
    partial = covered.model_copy(
        update={
            "placement": "lower_priority",
            "verdict": covered.verdict.model_copy(update={"label": "partial"}),
        }
    )
    text = render_markdown(with_findings(planted, partial))
    assert "## Lower priority" in text
    assert "### PARTIAL · medium importance · 0:06-0:12" in text
    assert '- Your notes: line 4: "window doubles every round trip"' in text
    assert "- Suggested:" not in text  # no fix was given


def test_missed_without_anchor(planted: Review) -> None:
    missed = by_id(planted, "w0-p2")
    assert missed.verdict is not None
    loose = missed.model_copy(
        update={"verdict": missed.verdict.model_copy(update={"fix_anchor_line": None})}
    )
    text = render_markdown(with_findings(planted, loose))
    assert "- Your notes: nothing found" in text
    assert '- Suggested: "3 duplicate ACKs -> fast retransmit"' in text


def test_failed_parts_listed(planted: Review) -> None:
    stats = planted.stats.model_copy(update={"failed_ranges": ((240.0, 485.5),)})
    text = render_markdown(planted.model_copy(update={"stats": stats}))
    assert "- 4:00-8:05: the model failed on this part of the lecture" in text


def test_summary_counts_are_grammatical(planted: Review) -> None:
    stats = planted.stats.model_copy(
        update={"points_kept": 1, "dropped": {}, "unjudged": (), "labels": {"missed": 1}}
    )
    text = render_markdown(planted.model_copy(update={"stats": stats}))
    assert "**1 teaching point:** 0 covered, 0 partial, 1 missed, 0 conflict." in text
    assert "0 findings dropped by checks." in text
    assert "not checked" not in text.split("## ")[0]


def relocated(review: Review, *, page: int | None = None, numbering: str = "line") -> Review:
    """The same review, as if the notes came from a PDF (page) or a Word file (paragraph)."""
    lines = tuple(line.model_copy(update={"page": page}) for line in review.notes.lines)
    notes = review.notes.model_copy(update={"lines": lines, "numbering": numbering})
    return review.model_copy(update={"notes": notes})


def test_pdf_notes_are_cited_by_page(planted: Review) -> None:
    text = render_markdown(relocated(planted, page=2))
    assert '- Your notes: page 2: "timeout -> window halves"' in text
    assert '- Suggested: page 2: "timeout -> window drops to 1 segment' in text
    assert '- Your notes: nothing in "Loss" (page 2)' in text
    assert (
        '- Suggested: page 2, after "timeout -> window halves": "3 duplicate ACKs -> fast' in text
    )
    assert "line 7" not in text


def test_word_notes_are_cited_by_heading(planted: Review) -> None:
    text = render_markdown(relocated(planted, numbering="paragraph"))
    assert '- Your notes: under "Loss": "timeout -> window halves"' in text
    assert '- Your notes: nothing in "Loss"\n' in text
    assert '- Suggested: under "Loss", after "timeout -> window halves": "3 duplicate ACKs' in text
    assert "line 7" not in text


def test_cited_word_heading_has_no_markdown_marker(planted: Review) -> None:
    conflict = by_id(planted, "w0-p1")
    assert conflict.verdict is not None
    cited = conflict.model_copy(
        update={"verdict": conflict.verdict.model_copy(update={"note_lines": (6,)})}
    )
    word = relocated(with_findings(planted, cited), numbering="paragraph")
    assert '- Your notes: under "Loss": "Loss"' in render_markdown(word)
    assert '- Your notes: line 6: "## Loss"' in render_markdown(with_findings(planted, cited))


def test_unread_parts_are_named_in_the_header(planted: Review) -> None:
    notes = planted.notes.model_copy(update={"unread": ("2 images", "page 3")})
    text = render_markdown(planted.model_copy(update={"notes": notes}))
    assert (
        "- Not read from your notes: 2 images, page 3. Points written there may show as missed.\n"
    ) in text.split("## ")[0]
