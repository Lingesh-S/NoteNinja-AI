from pathlib import Path

from noteninja.domain import Segment, Transcript
from noteninja.sources import read_lecture
from noteninja.sources.vtt import render_vtt


def test_vtt_round_trip(tmp_path: Path) -> None:
    texts = [
        (0.0, 2.5, "Slow start doubles the window."),
        (2.5, 2.5, "Then"),
        (59.999, 61.25, "if a < b & c > d --> stop, not &amp; or <b>"),
        (3723.004, 3730.0, "Past one hour."),
    ]
    segments = tuple(
        Segment(index=i, start=start, end=end, text=text)
        for i, (start, end, text) in enumerate(texts)
    )
    rendered = render_vtt(Transcript(source="a.mp3", segments=segments, sha256="0"))
    assert rendered.startswith("WEBVTT\n\n00:00:00.000 --> 00:00:02.500\nSlow start")
    (tmp_path / "a.vtt").write_text(rendered, encoding="utf-8")
    back = read_lecture(tmp_path / "a.vtt").segments
    assert [s.text for s in back] == [s.text for s in segments]
    assert [s.start for s in back] == [s.start for s in segments]
    assert all(abs(a.end - b.end) < 0.002 for a, b in zip(back, segments, strict=True))
