"""Local transcription with faster-whisper, on the GPU when it works and else on the CPU."""

import importlib
import importlib.util
import os
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

from noteninja.config import Settings
from noteninja.domain import TranscriptionInfo
from noteninja.errors import AudioUnavailableError, InputError
from noteninja.sources.gpu import GPU_COMPUTE_TYPE, cuda_problem, library_problem
from noteninja.sources.transcriber import (
    LANGUAGES,
    SPEECH_MODELS,
    UNSPACED_LANGUAGES,
    SecondsCallback,
    SpeechModel,
    Transcription,
    Word,
)

SAMPLE_RATE = 16000
MODEL_FILES = ("config.json", "model.bin", "tokenizer.json")
COMPUTE_TYPES = {"cuda": GPU_COMPUTE_TYPE, "cpu": "int8"}
# faster-whisper prepares a whole recording in memory, about 60 MB for each minute, so a lecture
# is transcribed in pieces. Each is cut at the quietest moment of its last minute.
_PIECE_SECONDS = 600
_CUT_SECONDS = 60
_QUIET_SAMPLES = SAMPLE_RATE // 2
# Without conditioning, one mistake isn't carried into the rest of the lecture.
TRANSCRIBE_OPTIONS: dict[str, Any] = {
    "beam_size": 5,
    "word_timestamps": True,
    "vad_filter": True,
    "condition_on_previous_text": False,
}


# How CTranslate2 and faster-whisper report a GPU failure, an unsupported setting and a bad model.
_FAILURES = (RuntimeError, ValueError, OSError)


class WhisperTranscriber:
    """Runs a downloaded Whisper model on this computer. Never connects to the internet.

    `on_fallback` is told why the CPU is used instead of the GPU, before that slower work starts.
    """

    def __init__(
        self,
        settings: Settings,
        *,
        load_model: Callable[..., Any] | None = None,
        gpu_problem: Callable[[], str | None] = cuda_problem,
        on_fallback: Callable[[str], None] | None = None,
    ) -> None:
        self._settings = settings
        self._model = SPEECH_MODELS[settings.audio_model]
        self._load_model = load_model or _load_model
        self._gpu_problem = gpu_problem
        self._on_fallback = on_fallback

    def check(self) -> None:
        settings = self._settings
        if settings.language not in LANGUAGES:
            raise InputError(
                f"{settings.language!r} isn't a language code the speech model knows. "
                "Set NOTENINJA_LANGUAGE to a code such as en, fr or de."
            )
        if settings.language in UNSPACED_LANGUAGES:
            raise InputError(
                f"NoteNinja can't review recordings in the language {settings.language!r} yet: "
                "it needs spaces to separate words."
            )
        if self._model.english_only and settings.language != "en":
            raise InputError(
                f"{settings.audio_model} only understands English. "
                "Set NOTENINJA_AUDIO_MODEL=large-v3-turbo for other languages."
            )
        require_extra()
        _go_offline()
        if problem := library_problem():
            raise AudioUnavailableError(f"Recordings can't be transcribed: {problem}")
        if not _is_downloaded(self._model):
            raise AudioUnavailableError(
                f"The speech model {settings.audio_model} isn't downloaded. "
                "Run: noteninja audio pull"
            )

    def transcribe(self, path: Path, on_progress: SecondsCallback | None = None) -> Transcription:
        try:
            return self._transcribe(path, on_progress)
        except MemoryError as error:
            raise AudioUnavailableError(
                "There is not enough memory to transcribe this recording. Close other programs "
                "and try again, or use a smaller model: NOTENINJA_AUDIO_MODEL=small.en."
            ) from error

    def _transcribe(self, path: Path, on_progress: SecondsCallback | None) -> Transcription:
        wanted = self._settings.audio_device
        problem = None if wanted == "cpu" else self._gpu_problem()
        if wanted == "cuda" and problem:
            raise AudioUnavailableError(f"The GPU can't be used: {problem}.")
        audio = _decode(path)
        if wanted != "cpu" and problem is None:
            try:
                return self._run(audio, "cuda", None, on_progress)
            except _FAILURES as error:
                if wanted == "cuda":
                    raise AudioUnavailableError(f"The GPU failed: {error}.") from error
                problem = f"the GPU failed ({error})"
        if problem and self._on_fallback:
            self._on_fallback(problem)
        try:
            return self._run(audio, "cpu", problem, on_progress)
        except _FAILURES as error:
            raise AudioUnavailableError(f"Transcription failed: {error}.") from error

    def _run(
        self, audio: Any, device: str, problem: str | None, on_progress: SecondsCallback | None
    ) -> Transcription:
        settings = self._settings
        total = round(len(audio) / SAMPLE_RATE)
        if on_progress:
            on_progress(0, total)
        model = self._load_model(
            self._model.repository,
            revision=self._model.revision,
            device=device,
            compute_type=COMPUTE_TYPES[device],
            local_files_only=True,
        )
        words: list[Word] = []
        try:
            for offset, piece in _pieces(audio):
                segments, _ = model.transcribe(
                    piece,
                    language=settings.language,
                    hotwords=settings.vocabulary.strip() or None,
                    **TRANSCRIBE_OPTIONS,
                )
                for segment in segments:  # the work happens here, one segment at a time
                    _add_segment(words, segment, offset)
                    if on_progress:
                        on_progress(min(round(offset + segment.end), total), total)
        finally:
            model.model.unload_model()  # frees the GPU for the review's own model
        if on_progress:
            on_progress(total, total)
        info = TranscriptionInfo(
            model=settings.audio_model,
            revision=self._model.revision,
            language=settings.language,
            device="cuda" if device == "cuda" else "cpu",
            fallback_reason=problem,
        )
        return Transcription(tuple(words), info)


def _pieces(audio: Any) -> Iterator[tuple[float, Any]]:
    """The recording in pieces of at most ten minutes, each with its start in seconds."""
    start, longest = 0, _PIECE_SECONDS * SAMPLE_RATE
    while len(audio) - start > longest:
        search_from = start + longest - _CUT_SECONDS * SAMPLE_RATE
        moments = audio[search_from : start + longest].reshape(-1, _QUIET_SAMPLES)
        quietest = int((moments**2).mean(axis=1).argmin())
        end = search_from + quietest * _QUIET_SAMPLES + _QUIET_SAMPLES // 2
        yield start / SAMPLE_RATE, audio[start:end]
        start = end
    yield start / SAMPLE_RATE, audio[start:]


def _add_segment(words: list[Word], segment: Any, offset: float) -> None:
    """Add a segment's words, joining a piece such as "-tree" to the word it belongs to."""
    first = True
    for word in segment.words or ():
        if not word.word.strip():
            continue
        start, end = offset + float(word.start), offset + float(word.end)
        if first or word.word[0].isspace():
            words.append(Word(start, end, word.word.strip()))
        else:
            begun = words.pop()
            words.append(Word(begun.start, end, begun.text + word.word.strip()))
        first = False


def require_extra() -> None:
    """Raise AudioUnavailableError with the install command if the audio extra is missing."""
    if all(importlib.util.find_spec(name) for name in ("av", "faster_whisper")):
        return
    if sys.version_info >= (3, 15):
        raise AudioUnavailableError(
            "Recordings need Python 3.14, because a library they use doesn't support newer "
            "versions yet. Captions work on every version."
        )
    raise AudioUnavailableError(
        "Recordings need the audio extra. Install it with: uv sync --extra audio "
        "(or --extra audio-gpu for an NVIDIA GPU)."
    )


def pull_model(settings: Settings) -> None:
    """Download the configured speech model from Hugging Face."""
    require_extra()
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    hub = importlib.import_module("huggingface_hub")
    model = SPEECH_MODELS[settings.audio_model]
    try:
        hub.snapshot_download(
            model.repository,
            revision=model.revision,
            allow_patterns=[*MODEL_FILES, "preprocessor_config.json", "vocabulary.*"],
        )
    except Exception as error:  # network, disk and Hugging Face errors share no base class
        raise AudioUnavailableError(f"Couldn't download {settings.audio_model}: {error}") from error


def _go_offline() -> None:
    """Switch off telemetry and downloads. Has to run before these libraries are imported.

    onnxruntime, which finds the speech, can send telemetry, and Hugging Face's library would
    otherwise look for newer model files.
    """
    for name in ("ORT_DISABLE_TELEMETRY", "HF_HUB_DISABLE_TELEMETRY", "HF_HUB_OFFLINE"):
        os.environ[name] = "1"


def _import_faster_whisper() -> Any:
    _go_offline()
    # The Windows build ignores the variable and records events through Windows itself.
    importlib.import_module("onnxruntime").disable_telemetry_events()
    return importlib.import_module("faster_whisper")


def _load_model(repository: str, **options: Any) -> Any:
    return _import_faster_whisper().WhisperModel(repository, **options)


def _is_downloaded(model: SpeechModel) -> bool:
    hub = importlib.import_module("huggingface_hub")
    return all(
        isinstance(hub.try_to_load_from_cache(model.repository, name, revision=model.revision), str)
        for name in MODEL_FILES
    )


def _decode(path: Path) -> Any:
    """The recording's sound as numbers, whatever the file format."""
    faster_whisper = _import_faster_whisper()
    try:
        return faster_whisper.decode_audio(str(path), sampling_rate=SAMPLE_RATE)
    except (OSError, ValueError, IndexError) as error:
        raise InputError(
            f"{path.name} can't be played, or has no sound. Check that it opens in a media player."
        ) from error
