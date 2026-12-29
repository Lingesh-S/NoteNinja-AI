"""Core data types. They are immutable, times are in seconds and line numbers start at 1."""

import itertools
from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

Importance = Literal["high", "medium", "low"]
Label = Literal["covered", "partial", "missed", "conflict"]
Placement = Literal["main", "worth_a_check", "lower_priority", "covered", "unchecked", "dropped"]


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Segment(_Frozen):
    """One caption cue or transcript line."""

    index: int = Field(ge=0)
    start: float = Field(ge=0)
    end: float
    text: str

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.end < self.start:
            raise ValueError("a segment can't end before it starts")
        if not self.text.strip():
            raise ValueError("a segment needs some text")
        return self


class Transcript(_Frozen):
    """A lecture as timed segments, sorted by start time."""

    source: str
    segments: tuple[Segment, ...] = Field(min_length=1)
    sha256: str

    @model_validator(mode="after")
    def _check_order(self) -> Self:
        for position, segment in enumerate(self.segments):
            if segment.index != position:
                raise ValueError(f"segment {position} has index {segment.index}")
        if any(b.start < a.start for a, b in itertools.pairwise(self.segments)):
            raise ValueError("segments must be sorted by start time")
        return self


class Window(_Frozen):
    """A slice of the transcript sent to the model in one call."""

    id: int = Field(ge=0)
    start: float
    end: float
    first_segment: int
    last_segment: int
    text: str
    segment_offsets: tuple[int, ...]


class NoteLine(_Frozen):
    """One line of the notes, with the headings above it and, for a PDF, its page."""

    number: int = Field(ge=1)
    text: str
    heading_path: tuple[str, ...]
    page: int | None = None


class Notes(_Frozen):
    """The notes, one entry per line of a text file (blank lines included) or per paragraph.

    `unread` names the parts that hold no readable text, such as "2 images" or "page 3".
    """

    source: str
    lines: tuple[NoteLine, ...]
    sha256: str
    numbering: Literal["line", "paragraph"] = "line"
    unread: tuple[str, ...] = ()

    @model_validator(mode="after")
    def _check_numbering(self) -> Self:
        for position, note_line in enumerate(self.lines, start=1):
            if note_line.number != position:
                raise ValueError(f"line {position} is numbered {note_line.number}")
        return self


class ModelInfo(_Frozen):
    """The exact model a review used."""

    name: str
    digest: str
    context_tokens: int


class TranscriptionInfo(_Frozen):
    """How a recording was transcribed. `fallback_reason` says why the GPU wasn't used."""

    model: str
    revision: str
    language: str
    device: Literal["cuda", "cpu"]
    fallback_reason: str | None = None


class TeachingPoint(_Frozen):
    """Something the lecturer taught, located in the transcript by its quote.

    `quote` is the lecturer's own words where the model's quote was found. `span` is where they
    are: character offsets into the transcript text, the segments joined by single spaces.
    """

    id: str
    window_id: int
    summary: str
    quote: str
    key_terms: tuple[str, ...]
    importance: Importance
    start: float
    end: float
    quote_score: float
    span: tuple[int, int]


class Verdict(_Frozen):
    """How the notes cover one teaching point, as judged by the model and cleaned by the checks."""

    point_id: str
    label: Label
    note_lines: tuple[int, ...]
    notes_quote: str | None
    explanation: str
    suggested_fix: str | None
    fix_anchor_line: int | None


class CheckResult(_Frozen):
    """The outcome of one evidence check on a finding."""

    name: str
    passed: bool
    detail: str = ""


class Finding(_Frozen):
    """A teaching point, its verdict and where it belongs in the report."""

    point: TeachingPoint
    verdict: Verdict | None
    placement: Placement
    score: int
    checks: tuple[CheckResult, ...]


class ReviewStats(_Frozen):
    """Counts that describe how a review went."""

    points_extracted: int
    points_kept: int
    duplicates_removed: int
    dropped: dict[str, int]
    labels: dict[str, int]
    unjudged: tuple[str, ...]
    failed_windows: tuple[int, ...]
    failed_batches: tuple[int, ...]
    failed_ranges: tuple[tuple[float, float], ...] = ()
    prompt_tokens: int = 0
    output_tokens: int = 0


class ReviewMeta(_Frozen):
    """What a review was run on, and with what."""

    noteninja_version: str
    created_at: datetime
    lecture: str
    notes: str
    lecture_sha256: str
    notes_sha256: str
    model: ModelInfo
    prompts: dict[str, str]
    settings: dict[str, JsonValue]
    timings: dict[str, float]
    transcription: TranscriptionInfo | None = None


class Review(_Frozen):
    """A complete review: metadata, the notes it judged, findings and statistics.

    The notes are included so a report or the review UI can show the cited lines without
    reading the notes file again.
    """

    schema_version: Literal[1] = 1
    meta: ReviewMeta
    notes: Notes
    findings: tuple[Finding, ...]
    stats: ReviewStats
