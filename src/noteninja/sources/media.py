"""Recordings: transcribe one, or reuse the cached transcript, and cut it into segments."""

from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from noteninja.cache import Cache
from noteninja.config import Settings
from noteninja.domain import Segment, Transcript, TranscriptionInfo
from noteninja.errors import InputError
from noteninja.files import hash_file
from noteninja.sources.transcriber import (
    SPEECH_MODELS,
    SecondsCallback,
    Transcriber,
    Transcription,
    Word,
)
from noteninja.sources.whisper import TRANSCRIBE_OPTIONS

MEDIA_SUFFIXES = (".mp3", ".wav", ".m4a", ".mp4")

_MIN_SENTENCE_WORDS = 3
_MAX_WORDS = 30
_MAX_SECONDS = 10.0
_LONG_PAUSE = 1.5


def is_recording(path: Path) -> bool:
    """Whether this lecture is audio or video, going by its extension."""
    return path.suffix.lower() in MEDIA_SUFFIXES


def transcribe_lecture(
    path: Path,
    transcriber: Transcriber,
    cache: Cache,
    settings: Settings,
    *,
    before_run: Callable[[], None] | None = None,
    on_progress: SecondsCallback | None = None,
) -> tuple[Transcript, TranscriptionInfo]:
    """Return the transcript of a recording and how it was made.

    `before_run` is called only when there is no cached transcript, just before the work starts.
    """
    digest = hash_file(path)
    key = Cache.key(
        {
            "recording": digest,
            "model": settings.audio_model,
            "revision": SPEECH_MODELS[settings.audio_model].revision,
            "language": settings.language,
            "vocabulary": settings.vocabulary,
            "options": TRANSCRIBE_OPTIONS,
        }
    )
    result = _from_cache(cache.get("transcribe", key))
    if result is None:
        if before_run:
            before_run()
        result = transcriber.transcribe(path, on_progress)
        if result.words:
            info = result.info.model_dump(mode="json")
            cache.put("transcribe", key, {"words": result.words, "info": info})
    if not result.words:
        raise InputError(f"{path.name} has no speech that could be transcribed.")
    segments = words_to_segments(result.words)
    return Transcript(source=path.name, segments=segments, sha256=digest), result.info


def words_to_segments(words: Sequence[Word]) -> tuple[Segment, ...]:
    """Group words into caption-sized segments, ending at sentences and pauses."""
    groups: list[list[Word]] = []
    for word in words:
        if groups and not _starts_segment(groups[-1], word):
            groups[-1].append(word)
        else:
            groups.append([word])
    segments: list[Segment] = []
    for index, group in enumerate(groups):
        # Whisper's word times can overlap a little, and segments must not.
        start = max(group[0].start, segments[-1].end if segments else 0.0)
        end = max(start, *(word.end for word in group))
        text = " ".join(word.text for word in group)
        segments.append(Segment(index=index, start=start, end=end, text=text))
    return tuple(segments)


def _starts_segment(group: Sequence[Word], word: Word) -> bool:
    last = group[-1]
    sentence_done = last.text.endswith((".", "?", "!")) and len(group) >= _MIN_SENTENCE_WORDS
    return (
        sentence_done
        or word.start - last.end > _LONG_PAUSE
        or len(group) >= _MAX_WORDS
        or word.end - group[0].start > _MAX_SECONDS
    )


def _from_cache(stored: Mapping[str, Any] | None) -> Transcription | None:
    if stored is None:
        return None
    try:
        words = tuple(
            Word(float(start), float(end), str(text)) for start, end, text in stored["words"]
        )
        return Transcription(words, TranscriptionInfo.model_validate(stored["info"]))
    except KeyError, TypeError, ValueError:
        return None  # damaged, or written by an older version: transcribe again
