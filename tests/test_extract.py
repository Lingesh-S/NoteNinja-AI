import re
from pathlib import Path

import pytest
from helpers import transcript_of
from pydantic import BaseModel

from noteninja.cache import Cache
from noteninja.config import Settings
from noteninja.domain import Transcript
from noteninja.errors import ModelOutputError, ModelUnavailableError
from noteninja.llm.client import GenerationRequest
from noteninja.llm.fake import FakeLLMClient
from noteninja.llm.schemas import ExtractedPoint, ExtractionResult
from noteninja.pipeline.extract import extract_points
from noteninja.pipeline.windowing import make_windows

LECTURE = [
    "Today we look at how TCP controls congestion on busy links.",
    "The sender keeps a congestion window that it calls cwnd.",
    "When a timeout happens cwnd drops back to one segment.",
    "Then the sender goes into slow start all over again.",
    "Three duplicate ACKs trigger a fast retransmit instead.",
    "The receiver window caps how much data can be in flight.",
]


def transcript() -> Transcript:
    return transcript_of(durations=[5.0] * len(LECTURE), texts=LECTURE)


@pytest.fixture
def settings(clean_env: None, tmp_path: Path) -> Settings:
    # 10 s windows overlapping by 5 s: every segment except the ends is in two windows.
    return Settings(window_seconds=10, overlap_seconds=5, cache_dir=tmp_path / "cache")


def quote_every_sentence(request: GenerationRequest, schema: type[BaseModel]) -> BaseModel:
    """Answer with one point per lecture sentence that appears in the prompt."""
    points = [
        ExtractedPoint(summary=f"point: {s}", quote=s, key_terms=["cwnd"], importance="medium")
        for s in LECTURE
        if s in request.prompt
    ]
    return ExtractionResult(points=points)


def one_point(quote: str) -> FakeLLMClient:
    point = ExtractedPoint(summary="s", quote=quote, key_terms=["cwnd"], importance="high")
    return FakeLLMClient(lambda request, schema: ExtractionResult(points=[point]))


def test_points_get_timestamps_from_quotes(clean_env: None, tmp_path: Path) -> None:
    t = transcript()
    fake = one_point("When a timeout happens cwnd drops back to one segment.")
    outcome = extract_points(t, make_windows(t, 240, 30), fake, Cache(tmp_path), Settings())
    [point] = outcome.points
    assert (point.id, point.start, point.end) == ("w0-p0", 10.0, 15.0)
    assert (point.importance, point.key_terms, point.quote_score) == ("high", ("cwnd",), 100.0)
    assert outcome.extracted == 1


def test_paraphrased_quote_dropped(clean_env: None, tmp_path: Path) -> None:
    t = transcript()
    fake = one_point("the congestion window gets reset to its smallest possible value")
    outcome = extract_points(t, make_windows(t, 240, 30), fake, Cache(tmp_path), Settings())
    assert outcome.points == ()
    assert outcome.dropped == {"quote_not_found": 1}


def test_short_quote_dropped(clean_env: None, tmp_path: Path) -> None:
    t = transcript()
    fake = one_point("cwnd drops back")
    outcome = extract_points(t, make_windows(t, 240, 30), fake, Cache(tmp_path), Settings())
    assert outcome.points == ()
    assert outcome.dropped == {"quote_too_short": 1}


def points_reply(*items: tuple[str, str]) -> FakeLLMClient:
    """A fake that answers with one point per (summary, quote) pair."""
    points = [
        ExtractedPoint(summary=summary, quote=quote, key_terms=["cwnd"], importance="high")
        for summary, quote in items
    ]
    return FakeLLMClient(lambda request, schema: ExtractionResult(points=points))


def test_two_points_in_one_cue_are_both_kept(clean_env: None, tmp_path: Path) -> None:
    t = transcript_of(
        durations=[6.0],
        texts=[
            "Slow start doubles the window every round trip. "
            "A timeout drops the window back to one segment."
        ],
    )
    fake = points_reply(
        ("Slow start doubles cwnd", "Slow start doubles the window every round trip."),
        ("A timeout resets cwnd", "A timeout drops the window back to one segment."),
    )
    outcome = extract_points(t, make_windows(t, 240, 30), fake, Cache(tmp_path), Settings())
    assert len(outcome.points) == 2
    assert outcome.duplicates_removed == 0


def test_similar_summaries_of_different_sentences_are_kept(clean_env: None, tmp_path: Path) -> None:
    t = transcript_of(
        durations=[5.0, 5.0],
        texts=[
            "Under FCFS the average waiting time is seventeen milliseconds.",
            "Under SJF the average waiting time is three milliseconds.",
        ],
    )
    fake = points_reply(
        ("Under FCFS the average waiting time is 17 ms.", "Under FCFS the average waiting time"),
        ("Under SJF the average waiting time is 3 ms.", "Under SJF the average waiting time"),
    )
    outcome = extract_points(t, make_windows(t, 240, 30), fake, Cache(tmp_path), Settings())
    assert [p.start for p in outcome.points] == [0.0, 5.0]
    assert outcome.duplicates_removed == 0


def test_fuzzy_quote_shows_the_lecture_words(clean_env: None, tmp_path: Path) -> None:
    t = transcript()
    fake = one_point("When a timeout happens, cwnd drops back to one segment")
    outcome = extract_points(t, make_windows(t, 240, 30), fake, Cache(tmp_path), Settings())
    [point] = outcome.points
    assert point.quote_score < 100
    assert point.quote == "When a timeout happens cwnd drops back to one segment."


def test_fuzzy_quote_with_a_changed_number_dropped(clean_env: None, tmp_path: Path) -> None:
    t = transcript()
    fake = one_point("When a timeout happens cwnd drops back to two segments.")
    outcome = extract_points(t, make_windows(t, 240, 30), fake, Cache(tmp_path), Settings())
    assert outcome.points == ()
    assert outcome.dropped == {"quote_not_found": 1}


def test_requests_disable_thinking_and_omit_timestamps(settings: Settings) -> None:
    t = transcript()
    windows = make_windows(t, settings.window_seconds, settings.overlap_seconds)
    fake = FakeLLMClient(quote_every_sentence)
    extract_points(t, windows, fake, Cache(settings.cache_dir), settings)
    assert len(fake.requests) == len(windows)
    assert all(request.think is False for request in fake.requests)
    assert not any(re.search(r"\d\d:\d\d", request.prompt) for request in fake.requests)
    assert windows[0].text in fake.requests[0].prompt


def test_duplicates_across_windows_removed(settings: Settings) -> None:
    t = transcript()
    windows = make_windows(t, settings.window_seconds, settings.overlap_seconds)
    outcome = extract_points(
        t, windows, FakeLLMClient(quote_every_sentence), Cache(settings.cache_dir), settings
    )
    assert [p.start for p in outcome.points] == [0.0, 5.0, 10.0, 15.0, 20.0, 25.0]
    assert outcome.duplicates_removed == outcome.extracted - len(LECTURE)
    assert outcome.duplicates_removed > 0


def test_cached_run_makes_no_calls(settings: Settings) -> None:
    t = transcript()
    windows = make_windows(t, settings.window_seconds, settings.overlap_seconds)
    cache = Cache(settings.cache_dir)
    first = extract_points(t, windows, FakeLLMClient(quote_every_sentence), cache, settings)
    again = FakeLLMClient(quote_every_sentence)
    second = extract_points(t, windows, again, cache, settings)
    assert again.requests == []
    assert second.points == first.points


def test_stale_cache_entry_is_ignored(settings: Settings) -> None:
    t = transcript()
    windows = make_windows(t, settings.window_seconds, settings.overlap_seconds)
    cache = Cache(settings.cache_dir)
    first = extract_points(t, windows, FakeLLMClient(quote_every_sentence), cache, settings)
    for entry in settings.cache_dir.rglob("*.json"):
        entry.write_text('{"points": "written by an older version"}', encoding="utf-8")
    again = FakeLLMClient(quote_every_sentence)
    second = extract_points(t, windows, again, cache, settings)
    assert len(again.requests) == len(windows)
    assert second.points == first.points


def test_failed_window_recorded(settings: Settings) -> None:
    t = transcript()
    windows = make_windows(t, settings.window_seconds, settings.overlap_seconds)

    def fail_on_window_one(
        request: GenerationRequest, schema: type[BaseModel]
    ) -> BaseModel | Exception:
        if windows[1].text in request.prompt:
            return ModelOutputError("bad reply")
        return quote_every_sentence(request, schema)

    fake = FakeLLMClient(fail_on_window_one)
    outcome = extract_points(t, windows, fake, Cache(settings.cache_dir), settings)
    assert outcome.failed_windows == (1,)
    assert len(outcome.points) == len(LECTURE)  # neighbouring windows still cover every sentence


def test_model_unavailable_propagates(settings: Settings) -> None:
    t = transcript()
    windows = make_windows(t, settings.window_seconds, settings.overlap_seconds)
    fake = FakeLLMClient(lambda request, schema: ModelUnavailableError("Ollama is down"))
    with pytest.raises(ModelUnavailableError):
        extract_points(t, windows, fake, Cache(settings.cache_dir), settings)


def test_progress_reported(settings: Settings) -> None:
    t = transcript()
    windows = make_windows(t, settings.window_seconds, settings.overlap_seconds)
    calls: list[tuple[int, int]] = []
    extract_points(
        t,
        windows,
        FakeLLMClient(quote_every_sentence),
        Cache(settings.cache_dir),
        settings,
        on_progress=lambda done, total: calls.append((done, total)),
    )
    assert calls == [(i, len(windows)) for i in range(1, len(windows) + 1)]
