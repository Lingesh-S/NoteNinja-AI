from pathlib import Path

from evals.audio import find_lectures, recording_path
from evals.transcription import Measurement, summary_table

ROOT = Path(__file__).parents[2]


def row(noisy: bool, errors: float, *, device: str = "cuda") -> Measurement:
    return Measurement(
        model="small.en",
        device=device,
        lecture="a",
        noisy=noisy,
        vocabulary=False,
        word_error_rate=errors,
        terms_right=3,
        terms_said=4,
        audio_seconds=600,
        seconds=30,
        gpu_mib=1000 if noisy else 900,
    )


def test_summary_table() -> None:
    rows = [row(False, 0.02), row(False, 0.04), row(True, 0.1), row(False, 0.02, device="cpu")]
    assert summary_table(rows).splitlines()[2:] == [
        "| small.en | cuda | no | 3.0% | 10.0% | 9/12 | 20.0 | 1000 |",
        "| small.en | cpu | no | 2.0% | - | 3/4 | 20.0 | - |",
    ]


def test_every_lecture_says_its_terms() -> None:
    example = ROOT / "examples" / "tcp-congestion"
    lectures = find_lectures(ROOT / "evals" / "datasets" / "v0", example)
    assert [lecture.name for lecture in lectures] == [
        "b-tree-indexes",
        "cpu-scheduling",
        "gradient-descent",
        "tcp-congestion",
    ]
    for lecture in lectures:
        spoken = lecture.text.casefold()
        assert [term for term in lecture.terms if term.casefold() not in spoken] == []
        assert len(", ".join(lecture.terms)) <= 300


def test_recording_path() -> None:
    lecture = find_lectures(ROOT / "evals" / "datasets" / "v0")[0]
    assert recording_path(Path("x"), lecture, noisy=False) == Path("x/b-tree-indexes.mp3")
    assert recording_path(Path("x"), lecture, noisy=True) == Path("x/b-tree-indexes.noisy.mp3")
