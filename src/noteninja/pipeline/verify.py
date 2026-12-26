"""Checking model output against the source text, with plain code and no model."""

import bisect
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from rapidfuzz import fuzz

from noteninja.domain import (
    CheckResult,
    Finding,
    Notes,
    Placement,
    TeachingPoint,
    Transcript,
    Verdict,
    Window,
)
from noteninja.notes.places import places
from noteninja.text import normalize, word_count

MIN_QUOTE_WORDS = 4
MAX_FIX_CHARS = 200
_IMPORTANCE_RANK = {"high": 3, "medium": 2, "low": 1}
_SUMMARY_SIMILARITY = 85
_MIN_OVERLAP_SHARE = 0.5
_KEY_TERM_SIMILARITY = 90
_MIN_FUZZY_TERM_LENGTH = 4
_NEEDS_EVIDENCE = frozenset({"covered", "partial", "conflict"})
_NEEDS_NOTES_QUOTE = frozenset({"partial", "conflict"})

# The notes are sent as "L42: timeout -> cwnd halves", and models often copy the label.
_LINE_LABEL = re.compile(r"(?:^|[;,\n])\s*L\d+:", re.IGNORECASE)


@dataclass(frozen=True)
class QuoteMatch:
    """Where a quote was found.

    `text` is the lecturer's words at that place, widened to whole words; `span` gives their
    character offsets in the transcript text (segments joined by single spaces); `start` and
    `end` are the times of the segments they cover.
    """

    score: float
    start: float
    end: float
    span: tuple[int, int]
    text: str


def locate_quote(
    quote: str, window: Window, transcript: Transcript, threshold: int
) -> QuoteMatch | None:
    """Find a quote in its window. The timestamps come from the matched text, not the model.

    A close but inexact match is accepted only if it keeps the quote's numbers, so a quote with
    a changed figure ("two segments" for "one segment") counts as not found.
    """
    if word_count(quote) < MIN_QUOTE_WORDS:
        return None
    wanted = normalize(quote)
    haystack = normalize(window.text)
    position = haystack.text.find(wanted.text)
    if position >= 0:
        span = (position, position + len(wanted.text))
        score = 100.0
    elif len(wanted.text) > len(haystack.text):
        return None  # a quote longer than the window can't have come from it
    else:
        alignment = fuzz.partial_ratio_alignment(wanted.text, haystack.text, score_cutoff=threshold)
        if alignment is None or alignment.dest_end <= alignment.dest_start:
            return None
        span = (alignment.dest_start, alignment.dest_end)
        score = alignment.score
    start_char, end_char = _whole_words(window.text, *haystack.to_original(*span))
    if start_char >= end_char:
        return None
    text = window.text[start_char:end_char]
    if score < 100 and _numbers(quote) != _numbers(text):
        return None
    first = bisect.bisect_right(window.segment_offsets, start_char) - 1
    last = bisect.bisect_right(window.segment_offsets, end_char - 1) - 1
    segments = transcript.segments
    offset = sum(len(segment.text) + 1 for segment in segments[: window.first_segment])
    return QuoteMatch(
        score=score,
        start=segments[window.first_segment + first].start,
        end=segments[window.first_segment + last].end,
        span=(offset + start_char, offset + end_char),
        text=text,
    )


def _whole_words(text: str, start: int, end: int) -> tuple[int, int]:
    """Trim spaces off a character range, then widen it to whole words."""
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    while start > 0 and not text[start - 1].isspace():
        start -= 1
    while end < len(text) and not text[end].isspace():
        end += 1
    return start, end


_NUMBER_WORDS = frozenset(
    (  # noqa: SIM905 - a word list reads better as one string
        "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
        "fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy "
        "eighty ninety hundred thousand million billion trillion half halves halved quarter "
        "double doubles doubled twice triple tripled once single"
    ).split()
)


def _numbers(text: str) -> Counter[str]:
    """The figures in a text: digit runs and number words, normalised."""
    tokens = re.findall(r"\d+(?:[.,]\d+)*|[^\W\d_]+", normalize(text).text)
    return Counter(t for t in tokens if t[0].isdigit() or t in _NUMBER_WORDS)


def dedupe_points(points: Sequence[TeachingPoint]) -> tuple[tuple[TeachingPoint, ...], int]:
    """Remove the same point found twice, as happens where windows overlap.

    Two points are the same when their quotes cover the same lecture text: their spans overlap
    by more than half of the shorter one, or overlap at all and have near-identical summaries.
    Higher importance wins, then the longer quote, then the earlier point. Returns the kept
    points and how many went.
    """
    ranked = sorted(points, key=lambda p: (-_IMPORTANCE_RANK[p.importance], -len(p.quote), p.start))
    kept: list[TeachingPoint] = []
    for candidate in ranked:
        if not any(_are_duplicates(candidate, other) for other in kept):
            kept.append(candidate)
    kept.sort(key=lambda p: (p.start, p.end, p.span))
    return tuple(kept), len(points) - len(kept)


def _are_duplicates(a: TeachingPoint, b: TeachingPoint) -> bool:
    shared = min(a.span[1], b.span[1]) - max(a.span[0], b.span[0])
    if shared <= 0:
        return False
    shorter = min(a.span[1] - a.span[0], b.span[1] - b.span[0])
    if shared > _MIN_OVERLAP_SHARE * shorter:
        return True
    similarity = fuzz.token_set_ratio(normalize(a.summary).text, normalize(b.summary).text)
    return similarity >= _SUMMARY_SIMILARITY


def check_verdict(point: TeachingPoint, verdict: Verdict, notes: Notes, threshold: int) -> Finding:
    """Run the evidence checks on one verdict and decide where the finding belongs.

    Findings without evidence, or whose quote isn't in the cited lines, are dropped. A "missed"
    point whose key terms do appear in the notes goes to "worth a check", and so does a conflict
    or partial verdict that quotes nothing from the notes. Everything else is provisionally in
    the main list; ranking decides the final placement.
    """
    checks: list[CheckResult] = []
    needs_evidence = verdict.label in _NEEDS_EVIDENCE

    valid_lines = tuple(n for n in verdict.note_lines if 1 <= n <= len(notes.lines))
    removed = [n for n in verdict.note_lines if n not in valid_lines]
    checks.append(
        CheckResult(
            name="lines_exist",
            passed=not removed,
            detail=f"removed missing lines {removed}" if removed else "",
        )
    )

    has_evidence = bool(valid_lines) or not needs_evidence
    checks.append(
        CheckResult(
            name="evidence_present",
            passed=has_evidence,
            detail="" if has_evidence else "no valid note line cited",
        )
    )

    quote_ok = True
    unquoted = False  # a conflict or partial needs the notes' words to be shown and checked
    if needs_evidence and valid_lines and verdict.notes_quote:
        cited = [notes.lines[n - 1].text for n in valid_lines]
        quote_ok = _quote_in_lines(verdict.notes_quote, cited, threshold)
    elif valid_lines and verdict.label in _NEEDS_NOTES_QUOTE:
        unquoted = True
    checks.append(
        CheckResult(
            name="notes_quote_matches",
            passed=quote_ok and not unquoted,
            detail=(
                "no quote from the notes to check"
                if unquoted
                else ("" if quote_ok else "quote not found in the cited lines")
            ),
        )
    )

    term_lines = _lines_with_terms(point.key_terms, notes) if verdict.label == "missed" else []
    checks.append(
        CheckResult(
            name="absence_check",
            passed=not term_lines,
            detail=f"key terms appear {places(notes, term_lines)}" if term_lines else "",
        )
    )

    fix, anchor = verdict.suggested_fix, verdict.fix_anchor_line
    problems: list[str] = []
    if fix is not None and len(fix) > MAX_FIX_CHARS:
        fix, anchor = None, None
        problems.append(f"fix longer than {MAX_FIX_CHARS} characters")
    if anchor is not None and not 1 <= anchor <= len(notes.lines):
        problems.append(f"anchor line {anchor} doesn't exist")
        anchor = None
    checks.append(CheckResult(name="fix_sanity", passed=not problems, detail="; ".join(problems)))

    placement: Placement
    if not has_evidence or not quote_ok:
        placement = "dropped"
    elif term_lines or unquoted:
        placement = "worth_a_check"
    else:
        placement = "main"
    cleaned = verdict.model_copy(
        update={"note_lines": valid_lines, "suggested_fix": fix, "fix_anchor_line": anchor}
    )
    return Finding(point=point, verdict=cleaned, placement=placement, score=0, checks=tuple(checks))


def _quote_in_lines(quote: str, lines: Sequence[str], threshold: int) -> bool:
    """Whether the cited lines contain the quote, with or without the labels they were sent with."""
    unlabelled = _LINE_LABEL.sub(" ", quote)
    return _matches_lines(quote, lines, threshold) or (
        unlabelled != quote and _matches_lines(unlabelled, lines, threshold)
    )


def _matches_lines(quote: str, lines: Sequence[str], threshold: int) -> bool:
    wanted = normalize(quote).text
    if not wanted:
        return False
    candidates = [normalize(line).text for line in lines]
    candidates.append(" ".join(candidates))  # a quote may run across the cited lines
    for candidate in candidates:
        # partial_ratio aligns the shorter string inside the longer one, so a quote longer than
        # the line would "contain" the line and pass despite invented text. Compare it whole.
        if len(wanted) <= len(candidate):
            if fuzz.partial_ratio(wanted, candidate) >= threshold:
                return True
        elif fuzz.ratio(wanted, candidate) >= threshold:
            return True
    return False


def _lines_with_terms(terms: Sequence[str], notes: Notes) -> list[int]:
    """Line numbers where any key term appears, as a whole word or, if long, a close match."""
    found: list[int] = []
    patterns = [
        (normalized, re.compile(rf"(?<!\w){re.escape(normalized)}(?!\w)"))
        for normalized in (normalize(term).text for term in terms)
        if normalized
    ]
    for line in notes.lines:
        text = normalize(line.text).text
        if not text:
            continue
        for term, pattern in patterns:
            # partial_ratio aligns the shorter string inside the longer one, so a line shorter
            # than the term ("window") would "contain" it ("receiver window"). Compare it whole.
            similarity = (
                fuzz.partial_ratio(term, text) if len(term) <= len(text) else fuzz.ratio(term, text)
            )
            fuzzy = len(term) >= _MIN_FUZZY_TERM_LENGTH and similarity >= _KEY_TERM_SIMILARITY
            if pattern.search(text) or fuzzy:
                found.append(line.number)
                break
    return found
