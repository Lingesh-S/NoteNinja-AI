"""Making spoken versions of the synthetic lectures with Piper, an open-source voice.

Piper is GPL-3.0, so it's never a dependency: uvx runs it in an environment of its own.
"""

import os
import re
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from noteninja.sources import read_lecture

VOICE = "en_US-ljspeech-high"  # trained on public-domain recordings
NOISE_DB = -10.0  # white noise, relative to the speech
_NO_TELEMETRY = {"ORT_DISABLE_TELEMETRY": "1"}
_PIPER = ("uvx", "--python", "3.14", "--from", "piper-tts==1.9.2")
_SENTENCE_PAUSE = "0.4"
_BIT_RATE = 32_000


@dataclass(frozen=True)
class Lecture:
    """A lecture with a known text."""

    name: str
    folder: Path

    @property
    def text(self) -> str:
        """Exactly what the voice reads out."""
        segments = read_lecture(self.folder / "lecture.vtt").segments
        return " ".join(segment.text for segment in segments)

    @property
    def terms(self) -> list[str]:
        """Course terms that are easy to mishear."""
        listed = (self.folder / "vocabulary.txt").read_text(encoding="utf-8")
        return [term.strip() for term in listed.split(",")]


def find_lectures(dataset: Path, *extra: Path) -> list[Lecture]:
    """The lectures of the dataset, and any other folder with the same files."""
    folders = [*sorted(path for path in dataset.iterdir() if path.is_dir()), *extra]
    return [Lecture(folder.name, folder) for folder in folders]


def recording_path(folder: Path, lecture: Lecture, *, noisy: bool) -> Path:
    return folder / f"{lecture.name}{'.noisy' if noisy else ''}.mp3"


def make_recordings(lectures: Sequence[Lecture], folder: Path) -> list[Path]:
    """Write a clean and a noisy MP3 of each lecture, skipping the ones that exist."""
    folder.mkdir(parents=True, exist_ok=True)
    voice = folder / f"{VOICE}.onnx"
    if not voice.exists():
        download = ("python", "-m", "piper.download_voices", VOICE, "--download-dir", str(folder))
        _run_piper(*download)
    written: list[Path] = []
    for lecture in lectures:
        clean, noisy = (recording_path(folder, lecture, noisy=noise) for noise in (False, True))
        if clean.exists() and noisy.exists():
            continue
        speech = folder / f"{lecture.name}.wav"
        if not speech.exists():
            _speak(lecture.text, voice, speech)
        samples, rate = _read_wav(speech)
        _write_mp3(samples, rate, clean)
        _write_mp3(add_noise(samples, NOISE_DB), rate, noisy)
        written += [clean, noisy]
    return written


def add_noise(samples: Any, level_db: float) -> Any:
    """Add white noise at a level relative to the loudness of the speech, the same every time."""
    import numpy as np

    loudness = float(np.sqrt(np.mean(np.square(samples))))
    noise = np.random.default_rng(0).normal(0, loudness * 10 ** (level_db / 20), len(samples))
    return np.clip(samples + noise, -1, 1)


def _speak(text: str, voice: Path, target: Path) -> None:
    sentences = target.with_suffix(".txt")  # one per line, so Piper pauses between them
    sentences.write_text("\n".join(re.split(r"(?<=[.?!])\s+", text)), encoding="utf-8")
    partial = target.with_suffix(".part")
    command = ("piper", "-m", str(voice), "-i", str(sentences), "-f", str(partial))
    _run_piper(*command, "--sentence-silence", _SENTENCE_PAUSE)
    partial.replace(target)


def _run_piper(*command: str) -> None:
    subprocess.run([*_PIPER, *command], check=True, env=os.environ | _NO_TELEMETRY)


def _read_wav(path: Path) -> tuple[Any, int]:
    import wave

    import numpy as np

    with wave.open(str(path)) as audio:
        frames = audio.readframes(audio.getnframes())
        return np.frombuffer(frames, dtype=np.int16) / 32768, audio.getframerate()


def _write_mp3(samples: Any, rate: int, path: Path) -> None:
    import av
    import numpy as np

    whole = (samples * 32767).astype(np.int16)
    with av.open(str(path), "w") as container:
        stream: Any = container.add_stream("mp3", rate=rate)
        stream.layout, stream.bit_rate = "mono", _BIT_RATE
        for start in range(0, len(whole), rate):
            piece = whole[start : start + rate].reshape(1, -1)
            frame = av.AudioFrame.from_ndarray(piece, format="s16", layout="mono")
            frame.sample_rate, frame.pts = rate, start
            container.mux(stream.encode(frame))
        container.mux(stream.encode(None))
