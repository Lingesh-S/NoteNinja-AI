from itertools import pairwise
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from noteninja.cache import Cache
from noteninja.config import Settings
from noteninja.domain import Transcript
from noteninja.errors import InputError
from noteninja.sources.media import transcribe_lecture, words_to_segments
from noteninja.sources.transcriber import FakeTranscriber, Word

WORDS = (Word(0, 0.4, "Slow"), Word(0.4, 0.8, "start"), Word(0.8, 1.4, "doubles."))


def spoken(text: str, *, start: float = 0, step: float = 0.3) -> list[Word]:
    return [
        Word(start + i * step, start + (i + 1) * step, word) for i, word in enumerate(text.split())
    ]


def split(words: list[Word]) -> list[str]:
    return [segment.text for segment in words_to_segments(words)]


@pytest.fixture
def settings(clean_env: None, tmp_path: Path) -> Settings:
    return Settings(cache_dir=tmp_path / "cache")


@pytest.fixture
def recording(tmp_path: Path) -> Path:
    path = tmp_path / "lecture.mp3"
    path.write_bytes(b"sound")
    return path


def test_segments_split_at_sentences_pauses_and_length() -> None:
    assert split(spoken("One two three. Yes. Four five six? Seven")) == [
        "One two three.",
        "Yes. Four five six?",
        "Seven",
    ]
    assert split([*spoken("before the pause"), *spoken("after it", start=2.5)]) == [
        "before the pause",
        "after it",
    ]
    many = [f"w{i}" for i in range(65)]
    assert [len(text.split()) for text in split(spoken(" ".join(many), step=0.1))] == [30, 30, 5]
    slow = words_to_segments(spoken(" ".join(many[:25]), step=1))
    assert [len(segment.text.split()) for segment in slow] == [10, 10, 5]
    assert words_to_segments([]) == ()


def test_overlapping_word_times() -> None:
    segments = words_to_segments(
        [Word(0, 1, "a"), Word(1, 2, "b"), Word(2, 3.5, "c."), Word(3.2, 3.4, "d")]
    )
    assert [(s.start, s.end, s.text) for s in segments] == [(0, 3.5, "a b c."), (3.5, 3.5, "d")]


times = st.floats(min_value=0, max_value=60)
words = st.builds(Word, times, times, st.from_regex(r"[a-z]{1,8}[.?!]?", fullmatch=True))


@given(st.lists(words, min_size=1, max_size=120))
def test_every_word_kept_once_in_order(spoken_words: list[Word]) -> None:
    segments = words_to_segments(spoken_words)
    transcript = Transcript(source="a.mp3", segments=segments, sha256="0")
    assert " ".join(s.text for s in transcript.segments) == " ".join(w.text for w in spoken_words)
    assert all(before.end <= after.start for before, after in pairwise(segments))


def test_second_run_uses_cache(settings: Settings, recording: Path) -> None:
    transcriber, cache, before = FakeTranscriber(WORDS), Cache(settings.cache_dir), []
    results = [
        transcribe_lecture(
            recording, transcriber, cache, settings, before_run=lambda: before.append("run")
        )
        for _ in range(2)
    ]
    assert results[0] == results[1]
    transcript, info = results[0]
    assert (transcript.source, info.model) == ("lecture.mp3", "fake")
    assert [(s.start, s.end, s.text) for s in transcript.segments] == [
        (0, 1.4, "Slow start doubles.")
    ]
    assert transcriber.transcribed == [recording]
    assert before == ["run"]


@pytest.mark.parametrize(
    ("change", "runs"),
    [
        ({"vocabulary": "cwnd"}, 2),
        ({"language": "fr"}, 2),
        ({"audio_model": "small.en"}, 2),
        ({"audio_device": "cpu"}, 1),
    ],
)
def test_what_makes_a_new_cache_entry(
    change: dict[str, str], runs: int, settings: Settings, recording: Path
) -> None:
    transcriber, cache = FakeTranscriber(WORDS), Cache(settings.cache_dir)
    for each in (settings, settings.model_copy(update=change)):
        transcribe_lecture(recording, transcriber, cache, each)
    assert len(transcriber.transcribed) == runs


def test_damaged_cache_entry_is_replaced(settings: Settings, recording: Path) -> None:
    transcriber, cache = FakeTranscriber(WORDS), Cache(settings.cache_dir)
    first = transcribe_lecture(recording, transcriber, cache, settings)
    entry = next(settings.cache_dir.glob("transcribe/*/*.json"))
    entry.write_text('{"words": [[0, 1]], "info": {}}', encoding="utf-8")
    assert transcribe_lecture(recording, transcriber, cache, settings) == first
    assert len(transcriber.transcribed) == 2


def test_no_speech(settings: Settings, recording: Path) -> None:
    with pytest.raises(InputError, match="no speech"):
        transcribe_lecture(recording, FakeTranscriber(()), Cache(settings.cache_dir), settings)


def test_missing_recording(settings: Settings, tmp_path: Path) -> None:
    transcriber = FakeTranscriber(WORDS)
    with pytest.raises(InputError, match="Can't find"):
        transcribe_lecture(
            tmp_path / "missing.mp3", transcriber, Cache(settings.cache_dir), settings
        )
    assert transcriber.transcribed == []
