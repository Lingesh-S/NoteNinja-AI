import pytest

from noteninja.domain import Finding, Label, Notes, TeachingPoint, Verdict
from noteninja.notes import parse_note_lines
from noteninja.pipeline.verify import check_verdict

FILLER = "\n".join(f"filler line number {i}" for i in range(1, 51))
NOTES_TEXT = FILLER + "\nreceiver advertises rwnd in every ACK\nslow start doubles cwnd\n"


def notes(text: str = NOTES_TEXT) -> Notes:
    return Notes(source="notes.md", lines=parse_note_lines(text, markdown=True), sha256="n" * 64)


def point(key_terms: tuple[str, ...] = ("cwnd",)) -> TeachingPoint:
    return TeachingPoint(
        id="w0-p0",
        window_id=0,
        summary="s",
        quote="a quote from the lecture",
        key_terms=key_terms,
        importance="high",
        start=1.0,
        end=2.0,
        quote_score=100.0,
        span=(0, 10),
    )


def verdict(
    label: Label,
    note_lines: tuple[int, ...] = (),
    notes_quote: str | None = None,
    suggested_fix: str | None = None,
    fix_anchor_line: int | None = None,
) -> Verdict:
    return Verdict(
        point_id="w0-p0",
        label=label,
        note_lines=note_lines,
        notes_quote=notes_quote,
        explanation="because",
        suggested_fix=suggested_fix,
        fix_anchor_line=fix_anchor_line,
    )


def check(finding: Finding, name: str) -> bool:
    return next(c.passed for c in finding.checks if c.name == name)


def test_check_names_in_order() -> None:
    finding = check_verdict(
        point(), verdict("covered", (52,), "slow start doubles cwnd"), notes(), 90
    )
    names = [c.name for c in finding.checks]
    assert names == [
        "lines_exist",
        "evidence_present",
        "notes_quote_matches",
        "absence_check",
        "fix_sanity",
    ]


def test_invalid_line_numbers_removed() -> None:
    finding = check_verdict(
        point(), verdict("covered", (52, 999), "slow start doubles cwnd"), notes(), 90
    )
    assert finding.verdict is not None
    assert finding.verdict.note_lines == (52,)
    assert not check(finding, "lines_exist")
    assert finding.placement == "main"


def test_covered_without_lines_dropped() -> None:
    finding = check_verdict(point(), verdict("covered", ()), notes(), 90)
    assert finding.placement == "dropped"
    assert not check(finding, "evidence_present")


def test_conflict_with_only_bad_lines_dropped() -> None:
    finding = check_verdict(point(), verdict("conflict", (999,), "anything"), notes(), 90)
    assert finding.placement == "dropped"


def test_notes_quote_mismatch_dropped() -> None:
    finding = check_verdict(
        point(),
        verdict("covered", (52,), "the sender never exceeds the receiver window"),
        notes(),
        90,
    )
    assert finding.placement == "dropped"
    assert not check(finding, "notes_quote_matches")


def test_notes_quote_matches_despite_case_and_punctuation() -> None:
    finding = check_verdict(
        point(), verdict("partial", (52,), "Slow start doubles CWND."), notes(), 90
    )
    assert finding.placement == "main"
    assert check(finding, "notes_quote_matches")


def test_notes_quote_with_invented_extra_text_dropped() -> None:
    # Line 52 is only "slow start doubles cwnd"; the rest of the quote is made up.
    quote = "slow start doubles cwnd and halves it after every timeout"
    finding = check_verdict(point(), verdict("covered", (52,), quote), notes(), 90)
    assert finding.placement == "dropped"


def test_notes_quote_spanning_two_cited_lines_accepted() -> None:
    quote = "receiver advertises rwnd in every ACK slow start doubles cwnd"
    finding = check_verdict(point(), verdict("covered", (51, 52), quote), notes(), 90)
    assert finding.placement == "main"


def test_missing_notes_quote_is_accepted_for_covered() -> None:
    finding = check_verdict(point(), verdict("covered", (52,), None), notes(), 90)
    assert finding.placement == "main"


def test_conflict_or_partial_without_notes_quote_goes_to_worth_a_check() -> None:
    for label in ("conflict", "partial"):
        finding = check_verdict(point(), verdict(label, (1,), None), notes(), 90)
        assert finding.placement == "worth_a_check", label
        result = next(c for c in finding.checks if c.name == "notes_quote_matches")
        assert not result.passed
        assert result.detail == "no quote from the notes to check"


def test_missed_with_present_key_term_goes_to_worth_a_check() -> None:
    finding = check_verdict(point(key_terms=("rwnd",)), verdict("missed"), notes(), 90)
    assert finding.placement == "worth_a_check"
    absence = next(c for c in finding.checks if c.name == "absence_check")
    assert not absence.passed
    assert "51" in absence.detail


def test_missed_with_hyphenated_key_term_goes_to_worth_a_check() -> None:
    text = "slow-start doubles the window\n"
    finding = check_verdict(point(key_terms=("slow start",)), verdict("missed"), notes(text), 90)
    assert finding.placement == "worth_a_check"


def test_missed_with_absent_terms_stays_main() -> None:
    finding = check_verdict(
        point(key_terms=("ssthresh", "fast recovery")), verdict("missed"), notes(), 90
    )
    assert finding.placement == "main"
    assert check(finding, "absence_check")


def test_short_line_does_not_contain_a_longer_term() -> None:
    # "Window" is part of "receiver window", not the other way round, so this miss stays main.
    short_lines = notes("# TCP\nWindow\nprefix\n")
    terms = ("receiver window", "leftmost prefix rule")
    finding = check_verdict(point(key_terms=terms), verdict("missed"), short_lines, 90)
    assert finding.placement == "main"
    assert check(finding, "absence_check")


def test_short_term_needs_whole_word() -> None:
    # "ack" appears only inside "ACKs"-free words here: "back" must not count as "ack".
    finding = check_verdict(point(key_terms=("ack",)), verdict("missed"), notes("go back\n"), 90)
    assert finding.placement == "main"


def test_long_fix_removed_and_bad_anchor_cleared() -> None:
    finding = check_verdict(
        point(),
        verdict("partial", (52,), "slow start doubles cwnd", "x" * 201, fix_anchor_line=999),
        notes(),
        90,
    )
    assert finding.verdict is not None
    assert (finding.verdict.suggested_fix, finding.verdict.fix_anchor_line) == (None, None)
    assert not check(finding, "fix_sanity")
    assert finding.placement == "main"


def test_bad_anchor_cleared_but_fix_kept() -> None:
    finding = check_verdict(
        point(key_terms=("ssthresh",)),
        verdict("missed", suggested_fix="ssthresh = cwnd / 2 on loss", fix_anchor_line=999),
        notes(),
        90,
    )
    assert finding.verdict is not None
    assert finding.verdict.suggested_fix == "ssthresh = cwnd / 2 on loss"
    assert finding.verdict.fix_anchor_line is None


@pytest.mark.parametrize(
    "quote",
    [
        "L2: timeout -> cwnd halves",
        "L2: timeout -> cwnd halves; L3: timer doubles",
        "l2:timeout -> cwnd halves\nL3: timer doubles",
    ],
)
def test_line_labels_in_the_quote_are_ignored(quote: str) -> None:
    # The notes are sent as "L2: timeout -> cwnd halves", and models often copy the label too.
    lines = notes("# Loss\ntimeout -> cwnd halves\ntimer doubles\n")
    finding = check_verdict(point(), verdict("conflict", (2, 3), quote), lines, 90)
    assert check(finding, "notes_quote_matches")
    assert finding.placement == "main"


def test_label_does_not_excuse_an_invented_quote() -> None:
    lines = notes("# Loss\ntimeout -> cwnd halves\n")
    invented = verdict("conflict", (2,), "L2: timeout -> cwnd drops to one")
    assert check_verdict(point(), invented, lines, 90).placement == "dropped"
    assert (
        check_verdict(point(), verdict("conflict", (2,), "L2:"), lines, 90).placement == "dropped"
    )


def test_notes_that_really_contain_a_label_still_match() -> None:
    lines = notes("caches\nL2: shared by all cores\n")
    finding = check_verdict(point(), verdict("covered", (2,), "L2: shared by all cores"), lines, 90)
    assert finding.placement == "main"


def test_label_on_a_single_cited_line() -> None:
    # Seen in a real review: three correct conflicts were dropped because of the label. From two
    # digits on, it is long enough to push a short quote below the threshold.
    lines = notes("\n" * 22 + "timeout -> cwnd halves\n")
    quoted = verdict("conflict", (23,), "L23: timeout -> cwnd halves")
    assert check_verdict(point(), quoted, lines, 90).placement == "main"
