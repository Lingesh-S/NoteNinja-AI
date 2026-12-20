"""What the model returns. Deliberately small, and with no timestamps."""

from pydantic import BaseModel, Field

from noteninja.domain import Importance, Label


class ExtractedPoint(BaseModel):
    """One teaching point as the model reports it."""

    summary: str = Field(max_length=300)
    quote: str = Field(max_length=400)
    key_terms: list[str] = Field(min_length=1, max_length=5)
    importance: Importance


class ExtractionResult(BaseModel):
    """Every teaching point the model found in one window."""

    points: list[ExtractedPoint] = Field(max_length=40)


class ModelVerdict(BaseModel):
    """The model's judgement of how the notes cover one point."""

    point_id: str
    label: Label
    note_lines: list[int]
    notes_quote: str | None
    explanation: str = Field(max_length=300)
    suggested_fix: str | None
    fix_anchor_line: int | None


class ComparisonResult(BaseModel):
    """One verdict per point in a batch."""

    verdicts: list[ModelVerdict]
