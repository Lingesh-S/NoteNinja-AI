"""Runs the full review against a real Ollama server. Skipped unless selected with -m ollama."""

from pathlib import Path

import pytest

from noteninja.cache import Cache
from noteninja.config import Settings
from noteninja.llm.ollama_client import OllamaClient
from noteninja.pipeline.review import run_review

EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "tcp-congestion"
GATING_CHECKS = {"evidence_present", "notes_quote_matches", "absence_check"}


@pytest.mark.ollama
def test_review_example_with_real_model(clean_env: None, tmp_path: Path) -> None:
    settings = Settings(cache_dir=tmp_path / "cache")
    result = run_review(
        EXAMPLE / "lecture.vtt",
        EXAMPLE / "notes.md",
        OllamaClient(settings),
        Cache(settings.cache_dir),
        settings,
    )
    assert result.stats.failed_windows == ()
    main = [finding for finding in result.findings if finding.placement == "main"]
    assert main, "expected at least one finding in the main list"
    for finding in main:
        assert {check.name for check in finding.checks if check.passed} >= GATING_CHECKS
