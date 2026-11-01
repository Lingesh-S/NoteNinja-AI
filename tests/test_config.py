from pathlib import Path

import pytest
from pydantic import ValidationError

from noteninja.config import Settings

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.usefixtures("clean_env")
def test_defaults() -> None:
    s = Settings()
    assert (s.model, s.ollama_host) == ("qwen3.5:4b", "http://localhost:11434")
    assert (s.context_tokens, s.seed, s.timeout_seconds) == (16384, 7, 300)
    assert (s.window_seconds, s.overlap_seconds) == (240, 30)
    assert (s.quote_match_threshold, s.max_findings) == (90, 15)
    assert s.cache_dir == Path.home() / ".cache" / "noteninja"


@pytest.mark.usefixtures("clean_env")
def test_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NOTENINJA_MODEL", "phi4-mini")
    monkeypatch.setenv("NOTENINJA_SEED", "3")
    s = Settings()
    assert (s.model, s.seed) == ("phi4-mini", 3)


@pytest.mark.usefixtures("clean_env")
def test_overlap_must_be_shorter_than_window() -> None:
    with pytest.raises(ValidationError):
        Settings(window_seconds=60, overlap_seconds=60)


@pytest.mark.usefixtures("clean_env")
def test_threshold_bounds() -> None:
    with pytest.raises(ValidationError):
        Settings(quote_match_threshold=101)


@pytest.mark.usefixtures("clean_env")
def test_cache_dir_expands_user() -> None:
    assert Settings(cache_dir=Path("~/x")).cache_dir == Path.home() / "x"


def test_env_example_lists_every_setting() -> None:
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    for name in Settings.model_fields:
        assert f"NOTENINJA_{name.upper()}=" in text
