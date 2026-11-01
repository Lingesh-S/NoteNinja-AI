from helpers import transcript_of
from hypothesis import given
from hypothesis import strategies as st

from noteninja.pipeline.windowing import make_windows


def test_regular_windows() -> None:
    # 20 segments of 30 s covering 0-600 s.
    w = make_windows(transcript_of(durations=[30] * 20), 240, 30)
    assert [(x.start, x.end) for x in w] == [(0, 240), (210, 450), (420, 600)]
    assert [x.id for x in w] == [0, 1, 2]
    assert [(x.first_segment, x.last_segment) for x in w] == [(0, 7), (7, 14), (14, 19)]


def test_short_last_window_is_merged() -> None:
    # 9 segments of 30 s covering 0-270 s: the 60 s tail is shorter than 240 / 3.
    windows = make_windows(transcript_of(durations=[30] * 9), 240, 30)
    assert [(x.start, x.end, x.first_segment, x.last_segment) for x in windows] == [(0, 270, 0, 8)]


def test_single_segment() -> None:
    assert len(make_windows(transcript_of(durations=[12]), 240, 30)) == 1


def test_text_and_offsets() -> None:
    w = make_windows(transcript_of(texts=["a b", "c"], durations=[5, 5]), 240, 30)[0]
    assert w.text == "a b c"
    assert w.segment_offsets == (0, 4)


@given(st.lists(st.floats(1, 60), min_size=1, max_size=200))
def test_every_segment_covered(durations: list[float]) -> None:
    transcript = transcript_of(durations=durations)
    windows = make_windows(transcript, 240, 30)
    covered = {i for x in windows for i in range(x.first_segment, x.last_segment + 1)}
    assert covered == set(range(len(durations)))
    assert [x.start for x in windows] == sorted(x.start for x in windows)
    for window in windows:
        segments = transcript.segments[window.first_segment : window.last_segment + 1]
        assert window.text == " ".join(s.text for s in segments)
