"""The interface for turning a recording into timed words, and the speech models we support."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple, Protocol

from noteninja.domain import TranscriptionInfo

type SecondsCallback = Callable[[int, int], None]


class Word(NamedTuple):
    """One spoken word and when it was said, in seconds."""

    start: float
    end: float
    text: str


@dataclass(frozen=True)
class Transcription:
    """Everything said in a recording, and how it was transcribed."""

    words: tuple[Word, ...]
    info: TranscriptionInfo


@dataclass(frozen=True)
class SpeechModel:
    """A speech model on Hugging Face, fixed to one revision so results don't change."""

    repository: str
    revision: str
    size: str
    english_only: bool


SPEECH_MODELS = {
    "large-v3-turbo": SpeechModel(
        "mobiuslabsgmbh/faster-whisper-large-v3-turbo",
        "0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf",
        "1.6 GB",
        english_only=False,
    ),
    "distil-large-v3.5": SpeechModel(
        "distil-whisper/distil-large-v3.5-ct2",
        "9793ccc07920e0f830e1dba0343efcdf0ef8c903",
        "1.5 GB",
        english_only=True,
    ),
    "small.en": SpeechModel(
        "Systran/faster-whisper-small.en",
        "d1d751a5f8271d482d14ca55d9e2deeebbae577f",
        "0.5 GB",
        english_only=True,
    ),
}


class Transcriber(Protocol):
    """Anything that can turn a recording into timed words."""

    def check(self) -> None:
        """Raise AudioUnavailableError now if a transcription couldn't start. Cheap."""
        ...

    def transcribe(self, path: Path, on_progress: SecondsCallback | None = None) -> Transcription:
        """Transcribe a recording, reporting progress as (seconds done, seconds in total)."""
        ...


class FakeTranscriber:
    """Returns the words it was given, for tests, and records its calls."""

    def __init__(self, words: tuple[Word, ...], *, error: Exception | None = None) -> None:
        self._words = words
        self._error = error
        self.checks = 0
        self.transcribed: list[Path] = []

    def check(self) -> None:
        self.checks += 1
        if self._error is not None:
            raise self._error

    def transcribe(self, path: Path, on_progress: SecondsCallback | None = None) -> Transcription:
        self.transcribed.append(path)
        info = TranscriptionInfo(model="fake", revision="1", language="en", device="cpu")
        return Transcription(self._words, info)
