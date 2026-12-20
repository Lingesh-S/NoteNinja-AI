import itertools
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest
from helpers import REVIEW_FIXTURES, planted_client

from noteninja.cache import Cache
from noteninja.config import Settings
from noteninja.domain import Review
from noteninja.pipeline.review import run_review
from noteninja.report import format_time, load_review, render_json, render_markdown

GOLDEN = Path(__file__).parent / "golden" / "review.md"


@pytest.fixture
def planted_review(clean_env: None, tmp_path: Path) -> Review:
    ticks = itertools.count(start=0.0, step=1.0)
    return run_review(
        REVIEW_FIXTURES / "lecture.vtt",
        REVIEW_FIXTURES / "notes.md",
        planted_client(),
        Cache(tmp_path / "cache"),
        Settings(cache_dir=tmp_path / "cache"),
        clock=lambda: datetime(2026, 11, 1, 10, 0, tzinfo=UTC),
        timer=lambda: next(ticks),
    )


@pytest.mark.parametrize(
    ("seconds", "text"), [(0, "0:00"), (12.9, "0:12"), (1421, "23:41"), (3723, "1:02:03")]
)
def test_format_time(seconds: float, text: str) -> None:
    assert format_time(seconds) == text


def test_markdown_matches_golden(planted_review: Review) -> None:
    rendered = render_markdown(planted_review)
    if os.environ.get("UPDATE_GOLDEN") == "1":
        GOLDEN.write_text(rendered, encoding="utf-8", newline="\n")
    assert rendered == GOLDEN.read_text(encoding="utf-8")


def test_json_round_trip(planted_review: Review) -> None:
    restored = load_review(render_json(planted_review))
    assert restored == planted_review
    assert restored.schema_version == 1


def test_json_ends_with_one_newline(planted_review: Review) -> None:
    text = render_json(planted_review)
    assert text.endswith("}\n")
