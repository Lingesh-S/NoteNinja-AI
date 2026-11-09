import itertools
from pathlib import Path

from evals.long_lecture import concatenate_notes, concatenate_vtt, parts_for
from noteninja.sources import read_lecture

MINI = Path(__file__).resolve().parents[1] / "fixtures" / "evals" / "mini" / "photosynthesis"


def test_parts_cycle_until_target() -> None:
    lecture = MINI / "lecture.vtt"  # 18 seconds long
    assert parts_for([lecture], 50) == [lecture, lecture, lecture]


def test_concatenate_vtt(tmp_path: Path) -> None:
    long_vtt = tmp_path / "long.vtt"
    long_vtt.write_text(
        concatenate_vtt([MINI / "lecture.vtt"], target_seconds=100), encoding="utf-8"
    )
    segments = read_lecture(long_vtt).segments
    assert segments[-1].end >= 100
    assert all(a.start < b.start for a, b in itertools.pairwise(segments))
    assert segments[0].text == "Photosynthesis turns light energy into chemical energy in plants."


def test_concatenate_notes_labels_each_part() -> None:
    notes = concatenate_notes([MINI / "reference.md", MINI / "reference.md"])
    assert notes.count("# Part ") == 2
    assert notes.count("oxygen released when water is split") == 2
