import json
from datetime import date
from pathlib import Path

import pytest
from pydantic import BaseModel

from evals.report import write_results_table
from evals.run import ClientFactory, run_benchmark, run_timing
from noteninja.config import Settings
from noteninja.errors import ModelUnavailableError
from noteninja.llm.client import GenerationRequest, LLMClient
from noteninja.llm.fake import FakeLLMClient
from noteninja.llm.schemas import ComparisonResult, ExtractedPoint, ExtractionResult, ModelVerdict

MINI = Path(__file__).resolve().parents[1] / "fixtures" / "evals" / "mini"
SENTENCES = [
    "Photosynthesis turns light energy into chemical energy in plants.",
    "It takes place in the chloroplasts of the leaf cells.",
    "Plants release oxygen as a by-product of splitting water.",
]


def responder(request: GenerationRequest, schema: type[BaseModel]) -> BaseModel:
    if schema is ExtractionResult:
        terms = [["light", "chemical"], ["chloroplasts"], ["oxygen"]]
        return ExtractionResult(
            points=[
                ExtractedPoint(summary=s, quote=s, key_terms=k, importance="high")
                for s, k in zip(SENTENCES, terms, strict=True)
            ]
        )
    base = {"notes_quote": None, "explanation": "e", "suggested_fix": None, "fix_anchor_line": None}
    return ComparisonResult(
        verdicts=[
            ModelVerdict(point_id="w0-p0", label="covered", note_lines=[2], **base),
            ModelVerdict(point_id="w0-p1", label="covered", note_lines=[3], **base),
            ModelVerdict(point_id="w0-p2", label="missed", note_lines=[], **base),
        ]
    )


def factory(settings: Settings) -> LLMClient:
    return FakeLLMClient(responder)


def test_run_benchmark_with_fake(clean_env: None, tmp_path: Path) -> None:
    path = run_benchmark(
        MINI,
        "fake",
        [1, 2],
        tmp_path / "results",
        client_factory=factory,
        cache_root=tmp_path / "cache",
        today=date(2026, 11, 9),
    )
    assert path.name == "2026-11-09-fake.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert {"model", "digest", "date", "seeds", "cases", "metrics"} <= set(data)
    assert {"evidence_pass_rate", "seconds_per_lecture_minute", "tokens"} <= set(data)
    assert data["seeds"] == [1, 2]
    assert len(data["cases"]) == 4  # 2 cases x 2 seeds
    # In the reference notes "oxygen" appears, so the miss goes to "worth a check" and isn't
    # shown: no false positive. In the gaps variant it's a true positive.
    assert data["metrics"]["precision"]["all"]["mean"] == 1.0
    assert data["metrics"]["recall"]["missed"]["mean"] == 1.0
    assert data["evidence_pass_rate"]["mean"] == 1.0


def test_results_table(clean_env: None, tmp_path: Path) -> None:
    results = tmp_path / "results"
    run_benchmark(
        MINI,
        "fake",
        [1],
        results,
        client_factory=factory,
        cache_root=tmp_path / "cache",
        today=date(2026, 11, 9),
    )
    table = tmp_path / "RESULTS.md"
    write_results_table(results, table)
    text = table.read_text(encoding="utf-8")
    assert "| fake |" in text
    assert "1.00" in text
    assert "| Failed cases |" in text


def test_run_timing_with_fake(clean_env: None, tmp_path: Path) -> None:
    path = run_timing(
        MINI,
        "fake",
        tmp_path / "results",
        target_seconds=60,
        client_factory=factory,
        today=date(2026, 11, 9),
    )
    assert path.name == "2026-11-09-fake-timing.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["lecture_minutes"] >= 1.0
    expected = data["seconds"] / data["lecture_minutes"]  # seconds per minute = minutes per hour
    assert data["minutes_per_lecture_hour"] == pytest.approx(expected, abs=0.1)


def test_timing_table_shows_minutes_per_lecture_hour(tmp_path: Path) -> None:
    results = tmp_path / "results"
    results.mkdir()
    timing = {
        "model": "m",
        "date": "2026-11-09",
        "lecture_minutes": 60.2,
        "seconds": 1500.0,
        "minutes_per_lecture_hour": 24.92,
    }
    (results / "2026-11-09-m-timing.json").write_text(json.dumps(timing), encoding="utf-8")
    table = tmp_path / "RESULTS.md"
    write_results_table(results, table)
    assert "| m | 2026-11-09 | 60.2 | 25.0 | 24.9 |" in table.read_text(encoding="utf-8")


def clocked_factory(clock: list[float], *, fail_without: str | None = None) -> ClientFactory:
    """A fake whose extraction calls take 60 s and comparison calls 1 s on `clock`.

    With `fail_without`, a comparison whose prompt lacks that text fails as if Ollama crashed.
    """

    def respond(request: GenerationRequest, schema: type[BaseModel]) -> BaseModel | Exception:
        if schema is ExtractionResult:
            clock[0] += 60.0
        else:
            clock[0] += 1.0
            if fail_without is not None and fail_without not in request.prompt:
                return ModelUnavailableError("Lost the connection to Ollama")
        return responder(request, schema)

    return lambda settings: FakeLLMClient(respond)


def test_speed_comes_only_from_reviews_that_ran_extraction(clean_env: None, tmp_path: Path) -> None:
    # The gaps case reuses the reference case's cached extraction, so counting it would make
    # a review look faster than it is.
    clock = [0.0]
    path = run_benchmark(
        MINI,
        "fake",
        [1],
        tmp_path / "results",
        client_factory=clocked_factory(clock),
        cache_root=tmp_path / "cache",
        timer=lambda: clock[0],
    )
    data = json.loads(path.read_text(encoding="utf-8"))
    assert [row["cold"] for row in data["cases"]] == [True, False]
    reference = data["cases"][0]
    expected = reference["seconds"] / reference["lecture_minutes"]
    assert data["seconds_per_lecture_minute"]["mean"] == pytest.approx(expected, rel=0.01)


def test_failed_case_is_recorded_and_the_run_goes_on(clean_env: None, tmp_path: Path) -> None:
    # Only the reference notes say "water is split", so the gaps case's comparison fails.
    path = run_benchmark(
        MINI,
        "fake",
        [1],
        tmp_path / "results",
        client_factory=clocked_factory([0.0], fail_without="water is split"),
        cache_root=tmp_path / "cache",
    )
    data = json.loads(path.read_text(encoding="utf-8"))
    reference, gaps = data["cases"]
    assert reference["error"] is None
    assert "Lost the connection" in gaps["error"]
    assert data["failed_cases"] == 1
    assert data["metrics"]["recall"]["missed"]["mean"] == 0.0  # its label counts as missed


def test_results_table_includes_run_notes(tmp_path: Path) -> None:
    results = tmp_path / "results"
    results.mkdir()
    (results / "NOTES.md").write_text("## Notes\n\n- measured on AC power\n", encoding="utf-8")
    table = tmp_path / "RESULTS.md"
    write_results_table(results, table)
    assert table.read_text(encoding="utf-8").endswith("## Notes\n\n- measured on AC power\n")
