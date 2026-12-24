import re
from pathlib import Path

import pytest
from pydantic import BaseModel

from noteninja.cache import Cache
from noteninja.config import Settings
from noteninja.domain import Notes, TeachingPoint
from noteninja.errors import ModelOutputError, NotesTooLongError
from noteninja.llm.client import GenerationRequest
from noteninja.llm.fake import FakeLLMClient
from noteninja.llm.schemas import ComparisonResult, ModelVerdict
from noteninja.notes import parse_note_lines
from noteninja.pipeline.compare import batch_points, compare_points, render_notes

NOTES_TEXT = "# TCP\n\nslow start doubles cwnd\ntimeout -> cwnd halves\n"


def notes(text: str = NOTES_TEXT) -> Notes:
    return Notes(source="notes.md", lines=parse_note_lines(text, markdown=True), sha256="n" * 64)


def point(point_id: str, quote: str = "a quote of several words") -> TeachingPoint:
    return TeachingPoint(
        id=point_id,
        window_id=0,
        summary="s",
        quote=quote,
        key_terms=("cwnd",),
        importance="medium",
        start=0.0,
        end=1.0,
        quote_score=100.0,
        span=(0, 10),
    )


def verdict(point_id: str, label: str = "covered") -> ModelVerdict:
    return ModelVerdict.model_validate(
        {
            "point_id": point_id,
            "label": label,
            "note_lines": [3],
            "notes_quote": "slow start doubles cwnd",
            "explanation": "because",
            "suggested_fix": None,
            "fix_anchor_line": None,
        }
    )


def judge_all(request: GenerationRequest, schema: type[BaseModel]) -> BaseModel:
    """Return a 'covered' verdict for every point id listed in the prompt."""
    ids = re.findall(r"^(\S+) \| ", request.prompt, flags=re.MULTILINE)
    return ComparisonResult(verdicts=[verdict(point_id) for point_id in ids])


@pytest.fixture
def settings(clean_env: None, tmp_path: Path) -> Settings:
    return Settings(cache_dir=tmp_path / "cache")


def test_batches_by_count() -> None:
    batches = batch_points([point(f"p{i:02d}") for i in range(45)])
    assert tuple(len(b) for b in batches) == (20, 20, 5)


def test_batches_by_token_budget() -> None:
    # Each line is 'pN | s | "<2000 x>"' = 2011 characters, about 503 tokens: 7 fit in 4000.
    batches = batch_points([point(f"p{i}", quote="x" * 2000) for i in range(10)])
    assert tuple(len(b) for b in batches) == (7, 3)


def test_render_notes_format() -> None:
    assert render_notes(notes("# TCP\n\nslow start doubles cwnd")) == (
        "L1: # TCP\nL2: \nL3: slow start doubles cwnd"
    )


def test_notes_too_long(clean_env: None, tmp_path: Path) -> None:
    small = Settings(context_tokens=2048, cache_dir=tmp_path)  # limit: 1024 tokens of notes
    long_notes = notes("a fairly long line of notes about congestion control\n" * 100)
    with pytest.raises(NotesTooLongError, match="Split them by lecture"):
        compare_points([point("p1")], long_notes, FakeLLMClient(judge_all), Cache(tmp_path), small)


def test_requests_include_notes_and_points(settings: Settings) -> None:
    fake = FakeLLMClient(judge_all)
    compare_points([point("p1")], notes(), fake, Cache(settings.cache_dir), settings)
    [request] = fake.requests
    assert "L3: slow start doubles cwnd" in request.prompt
    assert 'p1 | s | "a quote of several words"' in request.prompt
    assert request.think is False


def test_verdicts_mapped_by_point_id(settings: Settings) -> None:
    reply = ComparisonResult(verdicts=[verdict("p2", "missed"), verdict("p1", "covered")])
    fake = FakeLLMClient(lambda request, schema: reply)
    outcome = compare_points(
        [point("p1"), point("p2")], notes(), fake, Cache(settings.cache_dir), settings
    )
    assert outcome.verdicts["p1"].label == "covered"
    assert outcome.verdicts["p1"].note_lines == (3,)
    assert outcome.verdicts["p2"].label == "missed"
    assert outcome.unjudged == ()


def test_unknown_ids_ignored(settings: Settings) -> None:
    reply = ComparisonResult(
        verdicts=[verdict("zzz"), verdict("p1", "missed"), verdict("p1", "covered")]
    )
    fake = FakeLLMClient(lambda request, schema: reply)
    outcome = compare_points([point("p1")], notes(), fake, Cache(settings.cache_dir), settings)
    assert set(outcome.verdicts) == {"p1"}
    assert outcome.verdicts["p1"].label == "missed"  # the first verdict for an id wins


def test_missing_verdicts_are_unjudged(settings: Settings) -> None:
    reply = ComparisonResult(verdicts=[verdict("p1")])
    fake = FakeLLMClient(lambda request, schema: reply)
    outcome = compare_points(
        [point("p1"), point("p2")], notes(), fake, Cache(settings.cache_dir), settings
    )
    assert outcome.unjudged == ("p2",)


def test_failed_batch_marks_points_unjudged(settings: Settings) -> None:
    points = [point(f"p{i:02d}") for i in range(25)]

    def fail_second_batch(
        request: GenerationRequest, schema: type[BaseModel]
    ) -> BaseModel | Exception:
        if "p20 | " in request.prompt:
            return ModelOutputError("bad reply")
        return judge_all(request, schema)

    fake = FakeLLMClient(fail_second_batch)
    outcome = compare_points(points, notes(), fake, Cache(settings.cache_dir), settings)
    assert outcome.failed_batches == (1,)
    assert outcome.unjudged == ("p20", "p21", "p22", "p23", "p24")
    assert len(outcome.verdicts) == 20


def test_cached_comparison_makes_no_calls(settings: Settings) -> None:
    cache = Cache(settings.cache_dir)
    first = compare_points([point("p1")], notes(), FakeLLMClient(judge_all), cache, settings)
    again = FakeLLMClient(judge_all)
    second = compare_points([point("p1")], notes(), again, cache, settings)
    assert again.requests == []
    assert second.verdicts == first.verdicts


def test_no_points_makes_no_calls(settings: Settings) -> None:
    fake = FakeLLMClient(judge_all)
    outcome = compare_points([], notes(), fake, Cache(settings.cache_dir), settings)
    assert fake.requests == []
    assert (outcome.verdicts, outcome.unjudged) == ({}, ())


def test_cache_key_follows_parsed_lines(settings: Settings) -> None:
    # The same Word or PDF file can give different lines after its reader improves.
    fake = FakeLLMClient(judge_all)
    cache = Cache(settings.cache_dir)
    first, second = notes("# TCP\n\nslow start\n"), notes("# TCP\nslow start\n")
    assert first.sha256 == second.sha256
    compare_points([point("p1")], first, fake, cache, settings)
    compare_points([point("p1")], second, fake, cache, settings)
    assert len(fake.requests) == 2
