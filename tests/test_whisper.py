import importlib
import importlib.util
import os
import sys
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import ValidationError

from noteninja.config import Settings
from noteninja.errors import AudioUnavailableError, InputError
from noteninja.sources import whisper
from noteninja.sources.transcriber import SPEECH_MODELS, Word
from noteninja.sources.whisper import WhisperTranscriber

pytestmark = pytest.mark.usefixtures("clean_env")

SPOKEN = [(0.0, 0.5, " Slow"), (0.5, 0.9, " start"), (1.2, 1.8, " doubles.")]
WORDS = tuple(Word(start, end, text.strip()) for start, end, text in SPOKEN)
OUT_OF_MEMORY = RuntimeError("CUDA failed with error out of memory")


class StubModel:
    """Stands in for faster-whisper's WhisperModel, one word per segment."""

    def __init__(self, fail_after: int | None = None) -> None:
        self.fail_after = fail_after
        self.options: dict[str, Any] = {}
        self.unloaded = 0
        self.model = SimpleNamespace(unload_model=self._unload)

    def _unload(self) -> None:
        self.unloaded += 1

    def transcribe(self, audio: object, **options: Any) -> tuple[Iterator[Any], Any]:
        self.options = options
        return self._segments(), SimpleNamespace(language=options["language"])

    def _segments(self) -> Iterator[Any]:
        for position, (start, end, text) in enumerate(SPOKEN):
            if position == self.fail_after:
                raise OUT_OF_MEMORY
            yield SimpleNamespace(end=end, words=[SimpleNamespace(start=start, end=end, word=text)])


class Loader:
    """Hands out one stub per load and records how each was asked for."""

    def __init__(self, *models: StubModel) -> None:
        self.models = list(models)
        self.calls: list[dict[str, Any]] = []

    def __call__(self, repository: str, **options: Any) -> StubModel:
        self.calls.append({"repository": repository, **options})
        return self.models[len(self.calls) - 1]


@pytest.fixture(autouse=True)
def two_seconds_of_audio(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(whisper, "_decode", lambda path: [0.0] * 32000)


def transcriber(
    loader: Loader, *, gpu_problem: str | None = None, **settings: Any
) -> WhisperTranscriber:
    return WhisperTranscriber(
        Settings(**settings), load_model=loader, gpu_problem=lambda: gpu_problem
    )


def test_options_passed_to_model() -> None:
    loader = Loader(StubModel())
    progress: list[tuple[int, int]] = []
    result = transcriber(loader, vocabulary="cwnd, ssthresh").transcribe(
        Path("a.mp3"), lambda done, total: progress.append((done, total))
    )
    model = SPEECH_MODELS["large-v3-turbo"]
    assert loader.calls == [
        {
            "repository": model.repository,
            "revision": model.revision,
            "device": "cuda",
            "compute_type": "int8_float16",
            "local_files_only": True,
        }
    ]
    assert loader.models[0].options == {
        "language": "en",
        "beam_size": 5,
        "word_timestamps": True,
        "vad_filter": True,
        "condition_on_previous_text": False,
        "hotwords": "cwnd, ssthresh",
    }
    assert result.words == WORDS
    assert result.info.model == "large-v3-turbo"
    assert result.info.revision == model.revision
    assert (result.info.language, result.info.device) == ("en", "cuda")
    assert result.info.fallback_reason is None
    assert progress[-1] == (2, 2)


def test_no_vocabulary() -> None:
    loader = Loader(StubModel())
    transcriber(loader).transcribe(Path("a.mp3"))
    assert loader.models[0].options["hotwords"] is None


def test_cpu_when_there_is_no_gpu() -> None:
    loader = Loader(StubModel())
    result = transcriber(loader, gpu_problem="no NVIDIA GPU was found").transcribe(Path("a.mp3"))
    assert (loader.calls[0]["device"], loader.calls[0]["compute_type"]) == ("cpu", "int8")
    assert result.info.device == "cpu"
    assert result.info.fallback_reason == "no NVIDIA GPU was found"


def test_cpu_on_request_is_not_a_fallback() -> None:
    loader = Loader(StubModel())
    result = transcriber(loader, audio_device="cpu").transcribe(Path("a.mp3"))
    assert (result.info.device, result.info.fallback_reason) == ("cpu", None)


def test_gpu_failure_falls_back_to_cpu() -> None:
    gpu, cpu = StubModel(fail_after=2), StubModel()
    loader = Loader(gpu, cpu)
    result = transcriber(loader).transcribe(Path("a.mp3"))
    assert result.words == WORDS
    assert [call["device"] for call in loader.calls] == ["cuda", "cpu"]
    assert result.info.device == "cpu"
    assert "out of memory" in (result.info.fallback_reason or "")
    assert gpu.unloaded == cpu.unloaded == 1


def test_forced_gpu_does_not_fall_back() -> None:
    loader = Loader(StubModel(fail_after=1))
    with pytest.raises(AudioUnavailableError, match="out of memory"):
        transcriber(loader, audio_device="cuda").transcribe(Path("a.mp3"))
    assert len(loader.calls) == 1
    with pytest.raises(AudioUnavailableError, match="no NVIDIA GPU was found"):
        transcriber(
            Loader(), audio_device="cuda", gpu_problem="no NVIDIA GPU was found"
        ).transcribe(Path("a.mp3"))


def test_model_unloaded_afterwards() -> None:
    good, bad = StubModel(), StubModel(fail_after=0)
    transcriber(Loader(good)).transcribe(Path("a.mp3"))
    assert good.unloaded == 1
    with pytest.raises(AudioUnavailableError):
        transcriber(Loader(bad), audio_device="cpu").transcribe(Path("a.mp3"))
    assert bad.unloaded == 1


def test_telemetry_off_before_import(monkeypatch: pytest.MonkeyPatch) -> None:
    names = ("ORT_DISABLE_TELEMETRY", "HF_HUB_DISABLE_TELEMETRY", "HF_HUB_OFFLINE")
    for name in names:
        monkeypatch.setenv(name, "0")
    seen: dict[str, str | None] = {}
    order: list[str] = []

    def fake_import(name: str) -> object:
        seen.update({n: os.environ.get(n) for n in names})
        order.append(name)
        return SimpleNamespace(
            WhisperModel=lambda repository, **options: StubModel(),
            # On Windows the variable has no effect, and only this call turns the events off.
            disable_telemetry_events=lambda: order.append("events off"),
        )

    monkeypatch.setattr(importlib, "import_module", fake_import)
    WhisperTranscriber(Settings(), gpu_problem=lambda: None).transcribe(Path("a.mp3"))
    assert seen == dict.fromkeys(names, "1")
    assert order == ["onnxruntime", "events off", "faster_whisper"]


def test_extra_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(importlib.util, "find_spec", lambda name: None)
    monkeypatch.setattr(sys, "version_info", (3, 14, 0))
    with pytest.raises(AudioUnavailableError, match="uv sync --extra audio"):
        transcriber(Loader()).check()
    monkeypatch.setattr(sys, "version_info", (3, 15, 0))
    with pytest.raises(AudioUnavailableError, match=r"Python 3\.14"):
        transcriber(Loader()).check()


def test_model_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(importlib.util, "find_spec", lambda name: object())
    monkeypatch.setattr(whisper, "_is_downloaded", lambda model: False)
    with pytest.raises(AudioUnavailableError, match="noteninja audio pull"):
        transcriber(Loader()).check()
    monkeypatch.setattr(whisper, "_is_downloaded", lambda model: True)
    transcriber(Loader()).check()


@pytest.mark.parametrize("model", ["small.en", "distil-large-v3.5"])
def test_language_needs_multilingual_model(model: str) -> None:
    with pytest.raises(InputError, match="large-v3-turbo"):
        transcriber(Loader(), audio_model=model, language="fr").check()


def test_vocabulary_too_long() -> None:
    with pytest.raises(ValidationError, match="vocabulary"):
        Settings(vocabulary="x" * 301)


def test_pieces_of_one_word_are_joined(monkeypatch: pytest.MonkeyPatch) -> None:
    # Whisper starts every new word with a space. A piece without one belongs to the word before.
    pieces = [(0.0, 0.2, " a"), (0.2, 0.4, " B"), (0.4, 0.8, "-tree"), (0.9, 1.0, " index")]
    monkeypatch.setattr(sys.modules[__name__], "SPOKEN", pieces)
    words = transcriber(Loader(StubModel())).transcribe(Path("a.mp3")).words
    assert words == (Word(0.0, 0.2, "a"), Word(0.2, 0.8, "B-tree"), Word(0.9, 1.0, "index"))
