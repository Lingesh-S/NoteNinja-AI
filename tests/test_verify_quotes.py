from helpers import transcript_of
from hypothesis import assume, given
from hypothesis import strategies as st

from noteninja.domain import Importance, TeachingPoint, Transcript, Window
from noteninja.pipeline.verify import MIN_QUOTE_WORDS, dedupe_points, locate_quote
from noteninja.pipeline.windowing import make_windows

LECTURE = [
    "Today we look at how TCP controls congestion.",
    "The sender keeps a congestion window called cwnd.",
    "When a timeout happens, cwnd drops back to one segment",
    "and we go into slow start again.",
    "Three duplicate ACKs trigger fast retransmit instead.",
]


def lecture() -> tuple[Window, Transcript]:
    transcript = transcript_of(durations=[5.0] * len(LECTURE), texts=LECTURE)
    return make_windows(transcript, 240, 30)[0], transcript


def test_exact_quote() -> None:
    window, transcript = lecture()
    match = locate_quote("cwnd drops back to one segment", window, transcript, 90)
    assert match is not None
    assert (match.score, match.start, match.end) == (100.0, 10.0, 15.0)


def test_quote_spanning_two_segments() -> None:
    window, transcript = lecture()
    quote = "drops back to one segment and we go into slow start"
    match = locate_quote(quote, window, transcript, 90)
    assert match is not None
    assert (match.start, match.end) == (10.0, 20.0)


def test_quote_ignores_case_and_typography() -> None:
    window, transcript = lecture()
    match = locate_quote("THE SENDER keeps a congestion window", window, transcript, 90)
    assert match is not None
    assert (match.score, match.start, match.end) == (100.0, 5.0, 10.0)


def test_fuzzy_quote() -> None:
    window, transcript = lecture()
    match = locate_quote("and we go in to slow start again", window, transcript, 90)
    assert match is not None
    assert match.score >= 90
    assert (match.start, match.end) == (15.0, 20.0)


def test_paraphrase_not_found() -> None:
    window, transcript = lecture()
    quote = "the congestion window gets reset to its minimum"
    assert locate_quote(quote, window, transcript, 90) is None


def test_quote_from_notes_not_found() -> None:
    window, transcript = lecture()
    quote = "sender rate is limited by the minimum of cwnd and rwnd"
    assert locate_quote(quote, window, transcript, 90) is None


def test_quote_longer_than_window_rejected() -> None:
    transcript = transcript_of(durations=[3.0], texts=["cwnd drops to one"])
    window = make_windows(transcript, 240, 30)[0]
    quote = "cwnd drops to one segment and then slow start begins again"
    assert locate_quote(quote, window, transcript, 90) is None


def test_short_quote_rejected() -> None:
    window, transcript = lecture()
    assert locate_quote("cwnd drops back", window, transcript, 90) is None


@given(st.data())
def test_any_exact_run_is_located(data: st.DataObject) -> None:
    sizes = data.draw(st.lists(st.integers(1, 6), min_size=1, max_size=30))
    total = sum(sizes)
    assume(total >= MIN_QUOTE_WORDS)
    words = [f"w{i:03d}" for i in range(total)]
    texts: list[str] = []
    owner: list[int] = []  # owner[k] is the segment holding word k
    position = 0
    for segment_index, size in enumerate(sizes):
        texts.append(" ".join(words[position : position + size]))
        owner.extend([segment_index] * size)
        position += size
    transcript = transcript_of(durations=[1.0] * len(sizes), texts=texts)
    window = make_windows(transcript, 240, 30)[0]
    length = data.draw(st.integers(MIN_QUOTE_WORDS, total))
    first = data.draw(st.integers(0, total - length))
    match = locate_quote(" ".join(words[first : first + length]), window, transcript, 90)
    assert match is not None
    assert match.score == 100.0
    assert match.start == transcript.segments[owner[first]].start
    assert match.end == transcript.segments[owner[first + length - 1]].end


def test_match_reports_span_and_lecture_words() -> None:
    window, transcript = lecture()
    match = locate_quote("cwnd drops back to one segment", window, transcript, 90)
    assert match is not None
    full_text = " ".join(segment.text for segment in transcript.segments)
    assert match.text == "cwnd drops back to one segment"
    assert full_text[match.span[0] : match.span[1]] == match.text


def test_span_counts_from_the_start_of_the_transcript() -> None:
    transcript = transcript_of(durations=[100.0, 100.0, 100.0, 100.0], texts=LECTURE[:4])
    later = make_windows(transcript, 240, 30)[1]
    assert later.first_segment > 0
    match = locate_quote("and we go into slow start again", later, transcript, 90)
    assert match is not None
    full_text = " ".join(segment.text for segment in transcript.segments)
    assert full_text[match.span[0] : match.span[1]] == "and we go into slow start again."


def test_fuzzy_match_widened_to_whole_words() -> None:
    window, transcript = lecture()
    match = locate_quote("rops back to one segment and we go into slow", window, transcript, 90)
    assert match is not None
    assert match.text == "drops back to one segment and we go into slow"


def test_fuzzy_match_with_changed_number_rejected() -> None:
    window, transcript = lecture()
    assert locate_quote("cwnd drops back to two segments", window, transcript, 90) is None


def point(
    point_id: str,
    span: tuple[int, int],
    *,
    start: float = 10.0,
    importance: Importance = "medium",
    summary: str | None = None,
    quote: str = "a quote of several words",
) -> TeachingPoint:
    return TeachingPoint(
        id=point_id,
        window_id=0,
        summary=summary or f"{point_id} {point_id} {point_id}",  # shares no words with others
        quote=quote,
        key_terms=("term",),
        importance=importance,
        start=start,
        end=start + 5,
        quote_score=100.0,
        span=span,
    )


def test_dedupe_overlapping_spans() -> None:
    # (100, 150) and (110, 160) share 40 characters, 80% of the shorter one.
    kept, removed = dedupe_points(
        [point("a", (100, 150), importance="medium"), point("b", (110, 160), importance="high")]
    )
    assert [p.id for p in kept] == ["b"]
    assert removed == 1


def test_dedupe_similar_summaries_with_some_overlap() -> None:
    a = point("a", (100, 150), summary="Slow start doubles cwnd every round trip")
    b = point(
        "b",
        (140, 200),
        summary="slow start doubles cwnd every round trip.",
        quote="a much longer quote with many more words in it",
    )
    kept, removed = dedupe_points([a, b])
    assert [p.id for p in kept] == ["b"]
    assert removed == 1


def test_similar_summaries_of_separate_text_are_kept() -> None:
    a = point("a", (100, 150), summary="Under FCFS the average waiting time is 17 ms")
    b = point("b", (150, 200), summary="Under SJF the average waiting time is 3 ms")
    kept, removed = dedupe_points([a, b])
    assert [p.id for p in kept] == ["a", "b"]
    assert removed == 0


def test_same_cue_different_text_kept() -> None:
    # Same segment, so the same times, but different sentences in it.
    kept, removed = dedupe_points([point("a", (0, 40)), point("b", (41, 90))])
    assert [p.id for p in kept] == ["a", "b"]
    assert removed == 0


def test_distinct_points_kept() -> None:
    kept, removed = dedupe_points(
        [
            point("c", (300, 340), start=50),
            point("a", (0, 40), start=10),
            point("b", (100, 140), start=30),
        ]
    )
    assert [p.id for p in kept] == ["a", "b", "c"]
    assert removed == 0
