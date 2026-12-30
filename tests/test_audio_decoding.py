"""Decodes real files, so an update that breaks faster-whisper's audio reading is noticed.

Needs the audio extra but no speech model. Skipped without the extra, except in the CI job that
sets NOTENINJA_REQUIRE_AUDIO.
"""

import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from noteninja.errors import InputError
from noteninja.sources.transcriber import LANGUAGES
from noteninja.sources.whisper import SAMPLE_RATE, _decode, _pieces

HAS_AUDIO = importlib.util.find_spec("av") is not None
pytestmark = pytest.mark.skipif(
    not HAS_AUDIO and os.environ.get("NOTENINJA_REQUIRE_AUDIO") != "1",
    reason="the audio extra isn't installed",
)
SECONDS = 2


def write_tone(path: Path, codec: str) -> None:
    """Two seconds of a 440 Hz tone, encoded for the file's format."""
    import av
    import numpy as np

    rate = 44100
    times = np.arange(rate * SECONDS) / rate
    samples = (np.sin(2 * np.pi * 440 * times) * 8000).astype(np.int16)
    with av.open(str(path), "w") as container:
        stream: Any = container.add_stream(codec, rate=rate)
        stream.layout = "mono"
        frame = av.AudioFrame.from_ndarray(samples.reshape(1, -1), format="s16", layout="mono")
        frame.sample_rate = rate
        for packet in [*stream.encode(frame), *stream.encode(None)]:
            container.mux(packet)


@pytest.mark.parametrize(
    ("name", "codec"),
    [("a.mp3", "mp3"), ("a.wav", "pcm_s16le"), ("a.m4a", "aac"), ("a.mp4", "aac")],
)
def test_formats(name: str, codec: str, tmp_path: Path) -> None:
    write_tone(tmp_path / name, codec)
    audio = _decode(tmp_path / name)
    assert len(audio) / SAMPLE_RATE == pytest.approx(SECONDS, abs=0.1)
    assert abs(audio).max() > 0.1


def test_not_a_recording(tmp_path: Path) -> None:
    (tmp_path / "a.mp3").write_bytes(b"not sound" * 50)
    with pytest.raises(InputError, match=r"a\.mp3 can't be played"):
        _decode(tmp_path / "a.mp3")


def test_video_without_sound(tmp_path: Path) -> None:
    import av
    import numpy as np

    with av.open(str(tmp_path / "a.mp4"), "w") as container:
        stream: Any = container.add_stream("mpeg4", rate=5)
        stream.width, stream.height, stream.pix_fmt = 64, 64, "yuv420p"
        frame = av.VideoFrame.from_ndarray(np.zeros((64, 64, 3), dtype=np.uint8), format="rgb24")
        for packet in [*stream.encode(frame), *stream.encode(None)]:
            container.mux(packet)
    with pytest.raises(InputError, match="has no sound"):
        _decode(tmp_path / "a.mp4")


def test_libraries_are_offline_from_the_first_import() -> None:
    # Hugging Face's library reads its switches once, when it's imported, so this needs a new
    # process and the real order: check() first, then the transcription.
    code = """
from noteninja.config import Settings
from noteninja.errors import AudioUnavailableError
from noteninja.sources.whisper import WhisperTranscriber
try:
    WhisperTranscriber(Settings()).check()
except AudioUnavailableError:
    pass  # the speech model isn't downloaded here
from huggingface_hub import constants
print(constants.HF_HUB_OFFLINE, constants.HF_HUB_DISABLE_TELEMETRY)
"""
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.stdout.split() == ["True", "True"], result.stderr


def test_language_list_matches_faster_whisper() -> None:
    from faster_whisper.tokenizer import _LANGUAGE_CODES

    assert set(_LANGUAGE_CODES) == LANGUAGES


def test_long_recordings_are_cut_where_it_is_quiet() -> None:
    import numpy as np

    minutes = 25
    audio: Any = np.full(minutes * 60 * SAMPLE_RATE, 0.5, dtype=np.float32)
    quiet_at = (570, 1150)  # seconds; within the last minute of each ten-minute piece
    for second in quiet_at:
        audio[second * SAMPLE_RATE : (second + 1) * SAMPLE_RATE] = 0
    pieces = list(_pieces(audio))
    starts = [start for start, _ in pieces]
    assert starts[0] == 0
    assert [int(start) for start in starts[1:]] == list(quiet_at)
    assert sum(len(piece) for _, piece in pieces) == len(audio)
    assert max(len(piece) for _, piece in pieces) <= 600 * SAMPLE_RATE
    assert len(list(_pieces(audio[: 600 * SAMPLE_RATE]))) == 1
