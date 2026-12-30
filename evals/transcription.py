"""Measuring the speech models: errors, course terms, speed and GPU memory."""

import json
import subprocess
import threading
import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any

from evals.audio import Lecture, recording_path
from evals.wer import term_recall, word_error_rate
from noteninja.config import Settings
from noteninja.llm.ollama_client import OllamaClient
from noteninja.sources.whisper import WhisperTranscriber


@dataclass(frozen=True)
class Measurement:
    """One recording transcribed by one model."""

    model: str
    device: str
    lecture: str
    noisy: bool
    vocabulary: bool
    word_error_rate: float
    terms_right: int
    terms_said: int
    audio_seconds: float
    seconds: float  # including loading the model
    gpu_mib: int | None  # the most it added to the GPU memory in use before it started


def measure(
    lectures: Sequence[Lecture],
    recordings: Path,
    model: str,
    *,
    device: str = "cuda",
    noise: Sequence[bool] = (False, True),
    vocabulary: bool = False,
) -> Iterator[Measurement]:
    """Transcribe each recording once and compare it with what was really said."""
    OllamaClient(Settings()).release()  # a loaded review model would slow the GPU down
    for lecture in lectures:
        terms = ", ".join(lecture.terms) if vocabulary else ""
        options: dict[str, Any] = {"audio_model": model, "audio_device": device}
        transcriber = WhisperTranscriber(Settings(**options, vocabulary=terms))
        transcriber.check()
        for noisy in noise:
            path = recording_path(recordings, lecture, noisy=noisy)
            with _gpu_memory() as peak:
                started = time.perf_counter()
                result = transcriber.transcribe(path)
                seconds = time.perf_counter() - started
            heard = " ".join(word.text for word in result.words)
            right, said = term_recall(lecture.terms, lecture.text, heard)
            yield Measurement(
                model=model,
                device=result.info.device,
                lecture=lecture.name,
                noisy=noisy,
                vocabulary=vocabulary,
                word_error_rate=round(word_error_rate(lecture.text, heard), 4),
                terms_right=right,
                terms_said=said,
                audio_seconds=round(_length(path), 1),
                seconds=round(seconds, 1),
                gpu_mib=max(peak) - peak[0] if peak and result.info.device == "cuda" else None,
            )


def write_measurements(measurements: Sequence[Measurement], folder: Path) -> Path:
    """Save the measurements, one file a day, replacing an earlier run of the same day."""
    path = folder / f"{date.today().isoformat()}-transcription.json"
    rows = [asdict(measurement) for measurement in measurements]
    path.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8", newline="\n")
    return path


def summary_table(rows: Sequence[Measurement]) -> str:
    """A Markdown table with one row per model, device and vocabulary setting."""
    lines = [
        "| Model | Device | Vocabulary | Errors, clean | Errors, noisy | Terms right "
        "| Times real time | GPU memory (MiB) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for model, device, vocabulary in dict.fromkeys((r.model, r.device, r.vocabulary) for r in rows):
        group = [
            r for r in rows if (r.model, r.device, r.vocabulary) == (model, device, vocabulary)
        ]
        speed = sum(r.audio_seconds for r in group) / sum(r.seconds for r in group)
        right, said = sum(r.terms_right for r in group), sum(r.terms_said for r in group)
        memory = max((r.gpu_mib or 0 for r in group), default=0) if device == "cuda" else "-"
        lines.append(
            f"| {model} | {device} | {'yes' if vocabulary else 'no'} | {_errors(group, False)} "
            f"| {_errors(group, True)} | {right}/{said} | {speed:.1f} | {memory} |"
        )
    return "\n".join(lines)


def _errors(group: Sequence[Measurement], noisy: bool) -> str:
    rates = [r.word_error_rate for r in group if r.noisy == noisy]
    return f"{100 * sum(rates) / len(rates):.1f}%" if rates else "-"


def _length(path: Path) -> float:
    import av

    with av.open(str(path)) as container:
        return float((container.duration or 0) / av.time_base)


@contextmanager
def _gpu_memory() -> Iterator[list[int]]:
    """Samples the GPU memory in use, now and four times a second until the block ends."""
    query = ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"]
    done = threading.Event()

    def used() -> list[int]:
        try:
            return [int(subprocess.check_output(query, text=True).split()[0])]
        except OSError, subprocess.CalledProcessError, ValueError:
            return []

    samples = used()

    def sample() -> None:
        while samples and not done.wait(0.25):
            samples.extend(used())

    thread = threading.Thread(target=sample, daemon=True)
    thread.start()
    try:
        yield samples
    finally:
        done.set()
        thread.join()
