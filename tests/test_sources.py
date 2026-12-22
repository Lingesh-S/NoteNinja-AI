import hashlib
import itertools
from pathlib import Path

import pytest

from noteninja.errors import InputError
from noteninja.sources import parse_timestamp, read_lecture
from noteninja.sources.captions import parse_captions
from noteninja.text import word_count

FIX = Path(__file__).parent / "fixtures" / "lectures"


@pytest.mark.parametrize(
    ("value", "seconds"), [("00:01:02.500", 62.5), ("01:02.250", 62.25), ("00:00:03,400", 3.4)]
)
def test_parse_timestamp(value: str, seconds: float) -> None:
    assert parse_timestamp(value) == pytest.approx(seconds)


def test_read_vtt() -> None:
    t = read_lecture(FIX / "basic.vtt")
    assert len(t.segments) == 4
    assert (t.segments[0].start, t.segments[0].end) == (0.0, 4.5)
    assert t.segments[0].text == "Today we look at how TCP controls congestion."  # voice tag gone
    assert t.source == "basic.vtt"
    assert t.sha256 == hashlib.sha256((FIX / "basic.vtt").read_bytes()).hexdigest()


def test_read_srt_matches_vtt() -> None:
    srt = read_lecture(FIX / "basic.srt").segments
    vtt = read_lecture(FIX / "basic.vtt").segments
    assert [(s.start, s.end, s.text) for s in srt] == [(s.start, s.end, s.text) for s in vtt]


def test_read_timestamped_txt() -> None:
    t = read_lecture(FIX / "basic.txt")
    assert [s.start for s in t.segments] == [5.0, 12.0, 62.0]
    assert t.segments[0].end == 12.0
    assert t.segments[1].text == (
        "Today we cover congestion control, which keeps the network from collapsing."
    )
    # The last line ends at start + max(2.0, words / 2.5): 8 words -> 3.2 seconds.
    assert t.segments[2].end == pytest.approx(65.2)


def test_rollup_captions_deduplicated() -> None:
    # Cues: "the window" / "the window grows by one" / "grows by one every round trip"
    text = " ".join(s.text for s in read_lecture(FIX / "rollup.vtt").segments)
    assert text == "the window grows by one every round trip"


def test_long_cue_is_split() -> None:
    # One 90-second cue (10 s to 100 s) of 150 words.
    segs = read_lecture(FIX / "long_cue.vtt").segments
    assert len(segs) > 1
    assert all(word_count(s.text) <= 40 for s in segs)
    assert segs[0].start == 10.0
    assert segs[-1].end == 100.0
    assert all(a.start < b.start for a, b in itertools.pairwise(segs))
    assert sum(word_count(s.text) for s in segs) == 150


def test_overlapping_cues_clipped() -> None:
    a, b = read_lecture(FIX / "overlap.vtt").segments[:2]
    assert a.end == b.start == 4.0


def test_unsupported_extension(tmp_path: Path) -> None:
    (tmp_path / "x.pdf").write_bytes(b"%PDF")
    with pytest.raises(InputError, match=r"\.vtt, \.srt, \.txt"):
        read_lecture(tmp_path / "x.pdf")


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(InputError, match=r"nowhere\.vtt"):
        read_lecture(tmp_path / "nowhere.vtt")


def test_unreadable_path(tmp_path: Path) -> None:
    (tmp_path / "folder.vtt").mkdir()
    with pytest.raises(InputError, match="Can't read"):
        read_lecture(tmp_path / "folder.vtt")


def test_bad_timestamp() -> None:
    with pytest.raises(InputError, match="timestamp"):
        parse_timestamp("1:2:3:4")


def test_repeated_cue_extends_previous(tmp_path: Path) -> None:
    (tmp_path / "r.vtt").write_text(
        "WEBVTT\n\n00:00:00.000 --> 00:00:02.000\nthe window grows\n\n"
        "00:00:02.000 --> 00:00:03.500\nthe window grows\n",
        encoding="utf-8",
    )
    segments = read_lecture(tmp_path / "r.vtt").segments
    assert [(s.start, s.end, s.text) for s in segments] == [(0.0, 3.5, "the window grows")]


def test_blank_transcript_lines_dropped(tmp_path: Path) -> None:
    (tmp_path / "t.txt").write_text("[00:05]\n[00:07] hello there\n", encoding="utf-8")
    segments = read_lecture(tmp_path / "t.txt").segments
    assert [(s.start, s.text) for s in segments] == [(7.0, "hello there")]


def test_malformed_caption_file(tmp_path: Path) -> None:
    (tmp_path / "bad.vtt").write_text("this is not a caption file\n", encoding="utf-8")
    with pytest.raises(InputError, match="isn't a valid WebVTT file"):
        read_lecture(tmp_path / "bad.vtt")


def test_cue_ending_before_it_starts(tmp_path: Path) -> None:
    (tmp_path / "t.vtt").write_text(
        "WEBVTT\n\n00:00:05.000 --> 00:00:01.000\nbackwards cue\n", encoding="utf-8"
    )
    with pytest.raises(InputError, match="invalid cue timing"):
        read_lecture(tmp_path / "t.vtt")


def test_empty_file() -> None:
    with pytest.raises(InputError, match="no usable text"):
        read_lecture(FIX / "empty.vtt")


def test_non_utf8_transcript(tmp_path: Path) -> None:
    (tmp_path / "t.txt").write_bytes(b"[00:01] caf\xe9")
    with pytest.raises(InputError, match="UTF-8"):
        read_lecture(tmp_path / "t.txt")


def test_txt_without_timestamps(tmp_path: Path) -> None:
    (tmp_path / "t.txt").write_text("just some words\nand more words\n", encoding="utf-8")
    with pytest.raises(InputError, match="timestamp"):
        read_lecture(tmp_path / "t.txt")


def test_srt_cue_tags_and_entities_are_cleaned() -> None:
    srt = (
        "1\n00:00:01,000 --> 00:00:03,000\n<v Prof>Fish &amp; chips</v> <i>and</i> {\\an8}more\n\n"
        "2\n00:00:04,000 --> 00:00:05,000\nif a < b and c > d\n"
    )
    cues = parse_captions(srt, srt=True, name="x.srt")
    assert [c[2] for c in cues] == ["Fish & chips and more", "if a < b and c > d"]


def test_srt_cue_without_index_is_read() -> None:
    srt = (
        "1\n00:00:01,000 --> 00:00:02,000\nfirst\n\n00:00:03,000 --> 00:00:04,000\nno index here\n"
    )
    cues = parse_captions(srt, srt=True, name="x.srt")
    assert [c[2] for c in cues] == ["first", "no index here"]
