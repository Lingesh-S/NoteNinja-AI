import json
from datetime import date
from pathlib import Path

import pytest
from pydantic import BaseModel

from evals.report import write_results_table
from evals.run import run_benchmark, run_timing
from noteninja.config import Settings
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
