"""Loading the evaluation dataset: synthetic lectures, note variants and their labels.

Layout, one folder per lecture:

    <root>/<lecture-id>/lecture.vtt
    <root>/<lecture-id>/reference.md                 complete notes: a case with no labels
    <root>/<lecture-id>/variants/<name>.md           notes with known changes
    <root>/<lecture-id>/variants/<name>.labels.toml  one [[labels]] entry per change
"""

import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, cast

from noteninja.sources import parse_timestamp

LabelKind = Literal["missed", "conflict"]
_KINDS = ("missed", "conflict")


@dataclass(frozen=True)
class EvalLabel:
    """One change made to a note variant: a removed point or an altered fact."""

    kind: LabelKind
    start: float
    end: float
    quote: str


@dataclass(frozen=True)
class EvalCase:
    """A lecture paired with one version of its notes, and what a review should find."""

    lecture_id: str
    variant: str
    lecture_path: Path
    notes_path: Path
    labels: tuple[EvalLabel, ...]


def load_dataset(root: Path) -> tuple[EvalCase, ...]:
    """Every case in the dataset: each lecture's reference notes, then its variants."""
    cases: list[EvalCase] = []
    for folder in sorted(path for path in root.iterdir() if path.is_dir()):
        lecture = folder / "lecture.vtt"
        cases.append(EvalCase(folder.name, "reference", lecture, folder / "reference.md", ()))
        for notes in sorted((folder / "variants").glob("*.md")):
            labels = _read_labels(notes.with_suffix(".labels.toml"))
            cases.append(EvalCase(folder.name, notes.stem, lecture, notes, labels))
    return tuple(cases)


def _read_labels(path: Path) -> tuple[EvalLabel, ...]:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    labels: list[EvalLabel] = []
    for item in data.get("labels", []):
        kind = item["kind"]
        if kind not in _KINDS:
            raise ValueError(f"{path.name}: label kind {kind!r} must be one of {_KINDS}")
        labels.append(
            EvalLabel(
                kind=cast(LabelKind, kind),
                start=parse_timestamp(item["start"]),
                end=parse_timestamp(item["end"]),
                quote=item["quote"],
            )
        )
    return tuple(labels)
