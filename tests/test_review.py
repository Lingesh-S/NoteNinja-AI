from pathlib import Path

import pytest
from helpers import REVIEW_FIXTURES, planted_client, planted_responder
from pydantic import BaseModel

from noteninja.cache import Cache
from noteninja.config import Settings
from noteninja.domain import ModelInfo, Review
from noteninja.errors import (
    AudioUnavailableError,
    InputError,
    ModelOutputError,
    ModelUnavailableError,
)
from noteninja.llm.client import GenerationRequest
from noteninja.llm.fake import FakeLLMClient
from noteninja.llm.schemas import ComparisonResult, ExtractionResult, ModelVerdict
from noteninja.pipeline.review import run_review
from noteninja.report import render_markdown
from noteninja.sources import read_lecture
from noteninja.sources.transcriber import FakeTranscriber, SecondsCallback, Transcription, Word

LECTURE = REVIEW_FIXTURES / "lecture.vtt"
NOTES = REVIEW_FIXTURES / "notes.md"
GATING_CHECKS = {"evidence_present", "notes_quote_matches", "absence_check"}


class UnavailableModel(FakeLLMClient):
    def describe(self) -> ModelInfo:
        raise ModelUnavailableError("Model qwen3.5:4b is not pulled. Run: ollama pull qwen3.5:4b")


@pytest.fixture
def settings(clean_env: None, tmp_path: Path) -> Settings:
    return Settings(cache_dir=tmp_path / "cache")


def review(settings: Settings, client: FakeLLMClient | None = None) -> Review:
    return run_review(
        LECTURE, NOTES, client or planted_client(), Cache(settings.cache_dir), settings
    )


def test_end_to_end_with_fake(settings: Settings) -> None:
    result = review(settings)
    placements = [(f.point.id, f.placement) for f in result.findings]
    assert placements == [
        ("w0-p1", "main"),  # conflict, high importance: score 9
        ("w0-p2", "main"),  # missed, high importance: score 6
        ("w0-p0", "covered"),
        ("w0-p4", "unchecked"),
    ]
    stats = result.stats
    assert (stats.points_extracted, stats.points_kept, stats.duplicates_removed) == (5, 4, 0)
    assert stats.dropped == {"quote_not_found": 1}
    assert stats.labels == {"covered": 1, "conflict": 1, "missed": 1}
    assert stats.unjudged == ("w0-p4",)
    assert (stats.failed_windows, stats.failed_batches, stats.failed_ranges) == ((), (), ())


def test_timestamps_come_from_the_transcript(settings: Settings) -> None:
    conflict = review(settings).findings[0]
    assert (conflict.point.start, conflict.point.end) == (12.0, 18.0)


def test_main_findings_pass_every_check(settings: Settings) -> None:
    main = [f for f in review(settings).findings if f.placement == "main"]
    assert main
    for finding in main:
        assert {c.name for c in finding.checks if c.passed} >= GATING_CHECKS


def test_meta_and_notes_recorded(settings: Settings) -> None:
    result = review(settings)
    meta = result.meta
    assert (meta.lecture, meta.notes) == ("lecture.vtt", "notes.md")
    assert meta.prompts == {"extract": "extract.v1", "compare": "compare.v1"}
    assert meta.model.name == "fake"
    assert "cache_dir" not in meta.settings
    assert meta.settings["model"] == "qwen3.5:4b"
    assert set(meta.timings) == {"read", "extract", "compare", "check"}
    assert result.notes.lines[6].text == "- timeout -> window halves"


def test_all_windows_failed_raises_unavailable(settings: Settings) -> None:
    fake = FakeLLMClient(lambda request, schema: ModelOutputError("reply was not JSON"))
    with pytest.raises(ModelUnavailableError, match=r"Every model call failed.*not JSON"):
        review(settings, fake)


def test_inputs_checked_before_model(settings: Settings, tmp_path: Path) -> None:
    with pytest.raises(InputError):
        run_review(
            LECTURE,
            tmp_path / "missing.md",
            UnavailableModel(planted_responder),
            Cache(settings.cache_dir),
            settings,
        )


def test_describe_called_before_model_work(settings: Settings) -> None:
    fake = UnavailableModel(planted_responder)
    with pytest.raises(ModelUnavailableError):
        review(settings, fake)
    assert fake.requests == []


def test_failed_window_time_ranges_recorded(clean_env: None, tmp_path: Path) -> None:
    small = Settings(window_seconds=12, overlap_seconds=6, cache_dir=tmp_path)

    def fail_on_slow_start(
        request: GenerationRequest, schema: type[BaseModel]
    ) -> BaseModel | Exception:
        if schema is ExtractionResult and "In slow start" in request.prompt:
            return ModelOutputError("bad reply")
        return planted_responder(request, schema)

    result = run_review(LECTURE, NOTES, FakeLLMClient(fail_on_slow_start), Cache(tmp_path), small)
    assert result.stats.failed_windows
    assert all(end > start for start, end in result.stats.failed_ranges)
    assert len(result.stats.failed_ranges) == len(result.stats.failed_windows)


def test_progress_reports_both_stages(settings: Settings) -> None:
    stages: list[str] = []
    run_review(
        LECTURE,
        NOTES,
        planted_client(),
        Cache(settings.cache_dir),
        settings,
        on_progress=lambda stage, done, total: stages.append(stage),
    )
    assert stages == ["extract", "compare"]


def test_verdict_stage_drops_counted_by_reason(settings: Settings) -> None:
    def bad_evidence(request: GenerationRequest, schema: type[BaseModel]) -> BaseModel:
        if schema is ExtractionResult:
            return planted_responder(request, schema)
        base = {"explanation": "because", "suggested_fix": None, "fix_anchor_line": None}
        return ComparisonResult(
            verdicts=[
                ModelVerdict(  # cites nothing for a covered point
                    point_id="w0-p0", label="covered", note_lines=[], notes_quote=None, **base
                ),
                ModelVerdict(  # quotes text that isn't on line 7
                    point_id="w0-p1",
                    label="conflict",
                    note_lines=[7],
                    notes_quote="the window is reset to its starting size",
                    **base,
                ),
            ]
        )

    result = review(settings, FakeLLMClient(bad_evidence))
    assert result.stats.dropped == {
        "quote_not_found": 1,
        "no_evidence": 1,
        "notes_quote_mismatch": 1,
    }
    assert result.stats.labels == {}
    assert [f.placement for f in result.findings].count("dropped") == 2


@pytest.fixture
def recording(tmp_path: Path) -> Path:
    path = tmp_path / "lecture.mp3"
    path.write_bytes(b"sound")
    return path


def lecture_words() -> tuple[Word, ...]:
    """The words of the caption file, spread evenly over each cue."""
    return tuple(
        Word(s.start + i * (s.end - s.start) / n, s.start + (i + 1) * (s.end - s.start) / n, text)
        for s in read_lecture(LECTURE).segments
        for n in [len(s.text.split())]
        for i, text in enumerate(s.text.split())
    )


def review_recording(
    settings: Settings, recording: Path, client: FakeLLMClient, transcriber: FakeTranscriber
) -> Review:
    cache = Cache(settings.cache_dir)
    return run_review(recording, NOTES, client, cache, settings, transcriber=transcriber)


def test_recording_gives_the_same_findings(settings: Settings, recording: Path) -> None:
    result = review_recording(
        settings, recording, planted_client(), FakeTranscriber(lecture_words())
    )
    from_captions = review(settings)
    assert [(f.point.id, f.placement) for f in result.findings] == [
        (f.point.id, f.placement) for f in from_captions.findings
    ]
    assert result.meta.lecture == "lecture.mp3"
    assert result.meta.transcription is not None
    assert "transcribe" in result.meta.timings
    assert "`fake`" in render_markdown(result)
    assert "mishear" in render_markdown(result)
    assert from_captions.meta.transcription is None
    assert "mishear" not in render_markdown(from_captions)


def test_model_checked_before_transcribing(settings: Settings, recording: Path) -> None:
    transcriber = FakeTranscriber(lecture_words())
    with pytest.raises(ModelUnavailableError):
        review_recording(settings, recording, UnavailableModel(planted_responder), transcriber)
    assert transcriber.transcribed == []


def test_audio_checked_before_the_model(settings: Settings, recording: Path) -> None:
    transcriber = FakeTranscriber((), error=AudioUnavailableError("no audio extra"))
    with pytest.raises(AudioUnavailableError):
        review_recording(settings, recording, UnavailableModel(planted_responder), transcriber)


def test_model_released_before_transcribing(settings: Settings, recording: Path) -> None:
    client = planted_client()
    released_at: list[int] = []

    class Watching(FakeTranscriber):
        def transcribe(
            self, path: Path, on_progress: SecondsCallback | None = None
        ) -> Transcription:
            released_at.append(client.releases)
            return super().transcribe(path, on_progress)

    transcriber = Watching(lecture_words())
    for _ in range(2):  # the second run has the transcript already and needs no memory
        review_recording(settings, recording, client, transcriber)
    assert released_at == [1]
    assert client.releases == 1


def test_captions_never_touch_the_transcriber(settings: Settings) -> None:
    transcriber = FakeTranscriber((), error=AudioUnavailableError("no audio extra"))
    client = planted_client()
    run_review(LECTURE, NOTES, client, Cache(settings.cache_dir), settings, transcriber=transcriber)
    assert (transcriber.checks, client.releases) == (0, 0)


def test_missing_recording_found_first(settings: Settings, tmp_path: Path) -> None:
    transcriber = FakeTranscriber((), error=AudioUnavailableError("no audio extra"))
    with pytest.raises(InputError, match="Can't find"):
        review_recording(settings, tmp_path / "missing.mp3", planted_client(), transcriber)
