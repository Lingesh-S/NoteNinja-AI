import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from helpers import REVIEW_FIXTURES, planted_client, planted_responder
from pydantic import BaseModel
from typer.testing import CliRunner

from noteninja import __version__, cli
from noteninja.cache import Cache
from noteninja.config import Settings
from noteninja.domain import ModelInfo
from noteninja.errors import AudioUnavailableError, ModelOutputError, ModelUnavailableError
from noteninja.llm.client import GenerationRequest, LLMClient
from noteninja.llm.fake import FakeLLMClient
from noteninja.llm.schemas import ExtractionResult
from noteninja.sources.transcriber import (
    FakeTranscriber,
    SecondsCallback,
    Transcription,
    Word,
)

LECTURE = str(REVIEW_FIXTURES / "lecture.vtt")
NOTES = str(REVIEW_FIXTURES / "notes.md")
runner = CliRunner()
MAKE_TRANSCRIBER = cli.make_transcriber  # the real one, which the fixture below replaces
WORDS = (Word(0, 0.4, "Slow"), Word(0.4, 0.8, "start"), Word(0.8, 1.4, "doubles."))
NO_EXTRA = AudioUnavailableError("Recordings need the audio extra. Run: uv sync --extra audio")


@pytest.fixture(autouse=True)
def audio_ready(monkeypatch: pytest.MonkeyPatch) -> None:
    """No test loads a real speech model or looks for a real GPU."""
    use_transcriber(monkeypatch, FakeTranscriber(WORDS))
    monkeypatch.setattr(cli, "cuda_problem", lambda: None)


def use_transcriber(monkeypatch: pytest.MonkeyPatch, transcriber: FakeTranscriber) -> None:
    monkeypatch.setattr(cli, "make_transcriber", lambda settings: transcriber)


@pytest.fixture
def recording(cache_dir: Path, tmp_path: Path) -> str:
    path = tmp_path / "talk.mp3"
    path.write_bytes(b"sound")
    return str(path)


class UnavailableModel(FakeLLMClient):
    def describe(self) -> ModelInfo:
        raise ModelUnavailableError("Model qwen3.5:4b is not pulled. Run: ollama pull qwen3.5:4b")


@pytest.fixture
def cache_dir(clean_env: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "cache"
    monkeypatch.setenv("NOTENINJA_CACHE_DIR", str(folder))
    return folder


def use_client(monkeypatch: pytest.MonkeyPatch, client: LLMClient) -> list[Settings]:
    seen: list[Settings] = []

    def factory(settings: Settings) -> LLMClient:
        seen.append(settings)
        return client

    monkeypatch.setattr(cli, "make_client", factory)
    return seen


def test_review_writes_default_files(
    cache_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_client(monkeypatch, planted_client())
    result = runner.invoke(cli.app, ["review", LECTURE, NOTES])
    assert result.exit_code == 0, result.output
    assert (tmp_path / "notes.review.md").read_text(encoding="utf-8").startswith("# NoteNinja")
    data = json.loads((tmp_path / "notes.review.json").read_text(encoding="utf-8"))
    assert data["schema_version"] == 1
    assert "4 teaching points" in result.output
    assert "notes.review.md" in result.output


def test_review_custom_paths(
    cache_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_client(monkeypatch, planted_client())
    out, json_out = tmp_path / "out" / "r.md", tmp_path / "out" / "r.json"
    result = runner.invoke(
        cli.app, ["review", LECTURE, NOTES, "--out", str(out), "--json", str(json_out)]
    )
    assert result.exit_code == 0, result.output
    assert out.exists()
    assert json_out.exists()


def test_review_missing_lecture(cache_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    use_client(monkeypatch, planted_client())
    result = runner.invoke(cli.app, ["review", "no-such-lecture.vtt", NOTES])
    assert result.exit_code == 1
    assert "no-such-lecture.vtt" in result.output
    assert "Traceback" not in result.output


def test_review_unsupported_notes(
    cache_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_client(monkeypatch, planted_client())
    (tmp_path / "notes.docx").write_bytes(b"PK")
    result = runner.invoke(cli.app, ["review", LECTURE, str(tmp_path / "notes.docx")])
    assert result.exit_code == 1
    assert "Error:" in result.output


def test_review_model_unavailable(cache_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    use_client(monkeypatch, UnavailableModel(planted_responder))
    result = runner.invoke(cli.app, ["review", LECTURE, NOTES])
    assert result.exit_code == 2
    assert "ollama pull" in result.output
    assert "Traceback" not in result.output


def test_review_warns_on_failed_calls(cache_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail_comparison(
        request: GenerationRequest, schema: type[BaseModel]
    ) -> BaseModel | Exception:
        if schema is ExtractionResult:
            return planted_responder(request, schema)
        return ModelOutputError("bad reply")

    use_client(monkeypatch, FakeLLMClient(fail_comparison))
    result = runner.invoke(cli.app, ["review", LECTURE, NOTES])
    assert result.exit_code == 0, result.output
    assert "1 model call failed" in result.output


def test_review_survives_an_unwritable_cache(
    clean_env: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "taken").write_text("not a folder", encoding="utf-8")
    monkeypatch.setenv("NOTENINJA_CACHE_DIR", str(tmp_path / "taken" / "cache"))
    use_client(monkeypatch, planted_client())
    result = runner.invoke(cli.app, ["review", LECTURE, NOTES])
    assert result.exit_code == 0, result.output
    assert (tmp_path / "notes.review.md").exists()
    assert "Warning: results weren't cached" in result.output


def test_review_overrides(cache_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    seen = use_client(monkeypatch, planted_client())
    result = runner.invoke(
        cli.app,
        ["review", LECTURE, NOTES, "--model", "phi4-mini", "--max-findings", "3", "--no-cache"],
    )
    assert result.exit_code == 0, result.output
    assert (seen[0].model, seen[0].max_findings) == ("phi4-mini", 3)
    assert not list(cache_dir.rglob("*.json"))  # --no-cache wrote nothing


def test_review_uses_cache(cache_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    use_client(monkeypatch, planted_client())
    assert runner.invoke(cli.app, ["review", LECTURE, NOTES]).exit_code == 0
    again = planted_client()
    use_client(monkeypatch, again)
    assert runner.invoke(cli.app, ["review", LECTURE, NOTES]).exit_code == 0
    assert again.requests == []


def test_remote_host_notice(cache_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NOTENINJA_OLLAMA_HOST", "http://gpu-box.lan:11434")
    use_client(monkeypatch, planted_client())
    result = runner.invoke(cli.app, ["review", LECTURE, NOTES])
    assert "Note: sending lecture and notes text to Ollama at http://gpu-box.lan:11434" in (
        result.output
    )


def test_no_notice_for_local_host(cache_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    use_client(monkeypatch, planted_client())
    assert "Note: sending" not in runner.invoke(cli.app, ["review", LECTURE, NOTES]).output


def test_invalid_setting_is_an_input_error(
    cache_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NOTENINJA_QUOTE_MATCH_THRESHOLD", "500")
    use_client(monkeypatch, planted_client())
    result = runner.invoke(cli.app, ["review", LECTURE, NOTES])
    assert result.exit_code == 1
    assert "quote_match_threshold" in result.output


def test_doctor_ok(cache_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    use_client(monkeypatch, planted_client())
    result = runner.invoke(cli.app, ["doctor"])
    assert result.exit_code == 0, result.output
    assert "Python" in result.output
    assert "fake" in result.output
    assert "fake-digest" in result.output


def test_doctor_unavailable(cache_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    use_client(monkeypatch, UnavailableModel(planted_responder))
    result = runner.invoke(cli.app, ["doctor"])
    assert result.exit_code == 2
    assert "ollama pull qwen3.5:4b" in result.output


def test_cache_clear(cache_dir: Path) -> None:
    cache = Cache(cache_dir)
    cache.put("extract", Cache.key({"x": 1}), {"v": 1})
    cache.put("compare", Cache.key({"x": 2}), {"v": 2})
    result = runner.invoke(cli.app, ["cache", "clear"])
    assert result.exit_code == 0, result.output
    assert "Removed 2 cached results." in result.output


def test_version() -> None:
    result = runner.invoke(cli.app, ["--version"])
    assert result.exit_code == 0
    assert result.output.strip() == __version__


def test_python_dash_m() -> None:
    completed = subprocess.run(
        [sys.executable, "-m", "noteninja", "--version"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.strip() == __version__


def test_review_recording(recording: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    seen = use_client(monkeypatch, planted_client())
    result = runner.invoke(cli.app, ["review", recording, NOTES, "--vocab", "cwnd, RTT"])
    assert result.exit_code == 0, result.output
    assert seen[0].vocabulary == "cwnd, RTT"
    data = json.loads((tmp_path / "notes.review.json").read_text(encoding="utf-8"))
    assert data["meta"]["transcription"]["model"] == "fake"
    assert "Transcribed on this computer" in (tmp_path / "notes.review.md").read_text("utf-8")


def test_review_without_audio_extra(recording: str, monkeypatch: pytest.MonkeyPatch) -> None:
    use_client(monkeypatch, planted_client())
    use_transcriber(monkeypatch, FakeTranscriber((), error=NO_EXTRA))
    result = runner.invoke(cli.app, ["review", recording, NOTES])
    assert result.exit_code == 2
    assert "uv sync --extra audio" in result.output


class CpuTranscriber(FakeTranscriber):
    """Behaves like the real transcriber on a computer without a GPU, and then fails."""

    def __init__(self, settings: Settings, *, on_fallback: Callable[[str], None]) -> None:
        super().__init__(WORDS)
        self._on_fallback = on_fallback

    def transcribe(self, path: Path, on_progress: SecondsCallback | None = None) -> Transcription:
        self._on_fallback("no GPU here")
        raise AudioUnavailableError("stopped half-way")


@pytest.mark.parametrize("command", [["review"], ["transcribe"]])
def test_fallback_notice_comes_first(
    command: list[str], recording: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_client(monkeypatch, planted_client())
    monkeypatch.setattr(cli, "make_transcriber", MAKE_TRANSCRIBER)
    monkeypatch.setattr(cli, "WhisperTranscriber", CpuTranscriber)
    result = runner.invoke(
        cli.app, [*command, recording, *([NOTES] if command == ["review"] else [])]
    )
    assert result.exit_code == 2
    assert "CPU" in result.output
    assert result.output.index("no GPU here") < result.output.index("stopped half-way")


def test_transcribe_writes_vtt(
    recording: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = planted_client()
    use_client(monkeypatch, client)
    result = runner.invoke(cli.app, ["transcribe", recording])
    assert result.exit_code == 0, result.output
    assert "Slow start doubles." in (tmp_path / "talk.vtt").read_text(encoding="utf-8")
    assert "talk.vtt" in result.output
    assert client.releases == 1
    result = runner.invoke(cli.app, ["transcribe", recording, "--out", str(tmp_path / "b.vtt")])
    assert result.exit_code == 0, result.output
    assert (tmp_path / "b.vtt").exists()


def test_transcribe_keeps_existing_file(
    recording: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    transcriber = FakeTranscriber(WORDS)
    use_client(monkeypatch, planted_client())
    use_transcriber(monkeypatch, transcriber)
    (tmp_path / "talk.vtt").write_text("official captions", encoding="utf-8")
    result = runner.invoke(cli.app, ["transcribe", recording])
    assert result.exit_code == 1
    assert "--overwrite" in result.output
    assert (tmp_path / "talk.vtt").read_text(encoding="utf-8") == "official captions"
    assert transcriber.transcribed == []
    result = runner.invoke(cli.app, ["transcribe", recording, "--overwrite"])
    assert result.exit_code == 0, result.output
    assert "WEBVTT" in (tmp_path / "talk.vtt").read_text(encoding="utf-8")


def test_transcribe_needs_a_recording(cache_dir: Path) -> None:
    result = runner.invoke(cli.app, ["transcribe", LECTURE])
    assert result.exit_code == 1
    assert ".mp3" in result.output


def test_vocabulary_too_long(recording: str) -> None:
    result = runner.invoke(cli.app, ["transcribe", recording, "--vocab", "x" * 301])
    assert result.exit_code == 1
    assert "300" in result.output


def test_doctor_reports_audio(cache_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    use_client(monkeypatch, planted_client())
    result = runner.invoke(cli.app, ["doctor"])
    assert "Recordings: ready (large-v3-turbo on the GPU)" in result.output
    monkeypatch.setattr(cli, "cuda_problem", lambda: "no NVIDIA GPU was found")
    result = runner.invoke(cli.app, ["doctor"])
    assert "on the CPU: no NVIDIA GPU was found" in result.output


def test_doctor_without_audio_extra(cache_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    use_client(monkeypatch, planted_client())
    use_transcriber(monkeypatch, FakeTranscriber((), error=NO_EXTRA))
    result = runner.invoke(cli.app, ["doctor"])
    assert result.exit_code == 0, result.output
    assert "uv sync --extra audio" in result.output
    assert "Ready to review" in result.output


def test_audio_pull(cache_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def pull(settings: Settings) -> None:
        print(f"PULLING {settings.audio_model}")

    monkeypatch.setattr(cli, "pull_model", pull)
    result = runner.invoke(cli.app, ["audio", "pull"])
    assert result.exit_code == 0, result.output
    before, _, after = result.output.partition("PULLING large-v3-turbo")
    assert "1.6 GB" in before
    assert "mobiuslabsgmbh/faster-whisper-large-v3-turbo" in before
    assert "ready" in after
