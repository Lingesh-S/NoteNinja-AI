"""Decodes real files, so an update that breaks faster-whisper's audio reading is noticed.

Needs the audio extra but no speech model. Skipped without the extra, except in the CI job that
sets NOTENINJA_REQUIRE_AUDIO.
"""

import importlib.util
import os
from pathlib import Path
from typing import Any

import pytest

from noteninja.errors import InputError
from noteninja.sources.whisper import SAMPLE_RATE, _decode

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
