"""Scoring a review against the labelled changes in a note variant.

Only shown findings count: placement "main" or "lower_priority". A shown `missed` or `conflict`
finding is a true positive when a label of the same kind matches it, by time (within a
tolerance) or by a similar quote. Every label matches at most one finding.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field

from rapidfuzz import fuzz

from evals.dataset import EvalLabel
from noteninja.domain import Finding
from noteninja.text import normalize

KINDS = ("missed", "conflict")
_SHOWN = frozenset({"main", "lower_priority"})


def _zero() -> dict[str, int]:
    return dict.fromkeys(KINDS, 0)


@dataclass
class CaseScore:
    """Counts for one case, by label kind."""

    true_positives: dict[str, int] = field(default_factory=_zero)
    false_positives: dict[str, int] = field(default_factory=_zero)
    false_negatives: dict[str, int] = field(default_factory=_zero)
    wrong_kind: int = 0


@dataclass
class Metrics:
    """Precision, recall and F1 by kind, plus "all" kinds together. None when undefined."""

    precision: dict[str, float | None]
    recall: dict[str, float | None]
    f1: dict[str, float | None]


def score_case(
    findings: Sequence[Finding],
    labels: Sequence[EvalLabel],
    *,
    tolerance_s: float = 15.0,
    quote_threshold: int = 80,
) -> CaseScore:
    """Match shown findings to labels and count hits, false alarms and misses."""
    shown = [f for f in findings if f.placement in _SHOWN and _label(f) in KINDS]
    partials = [f for f in findings if f.placement in _SHOWN and _label(f) == "partial"]
    score = CaseScore()
    matched: set[int] = set()
    for label in sorted(labels, key=lambda item: item.start):
        candidates = [
            index
            for index, finding in enumerate(shown)
            if index not in matched
            and _label(finding) == label.kind
            and _matches(finding, label, tolerance_s, quote_threshold)
        ]
        if candidates:
            best = max(
                candidates,
                key=lambda i: (
                    _similarity(shown[i], label),
                    -abs(shown[i].point.start - label.start),
                ),
            )
            matched.add(best)
            score.true_positives[label.kind] += 1
        else:
            score.false_negatives[label.kind] += 1
            if any(_matches(f, label, tolerance_s, quote_threshold) for f in shown + partials):
                score.wrong_kind += 1
    for index, finding in enumerate(shown):
        if index not in matched:
            score.false_positives[_label(finding)] += 1
    return score


def summarize(scores: Sequence[CaseScore]) -> Metrics:
    """Pool the counts of several cases and compute the metrics."""
    tp = {kind: sum(s.true_positives[kind] for s in scores) for kind in KINDS}
    fp = {kind: sum(s.false_positives[kind] for s in scores) for kind in KINDS}
    fn = {kind: sum(s.false_negatives[kind] for s in scores) for kind in KINDS}
    for counts in (tp, fp, fn):
        counts["all"] = sum(counts[kind] for kind in KINDS)
    precision = {kind: _ratio(tp[kind], tp[kind] + fp[kind]) for kind in tp}
    recall = {kind: _ratio(tp[kind], tp[kind] + fn[kind]) for kind in tp}
    f1 = {kind: _f1(precision[kind], recall[kind]) for kind in tp}
    return Metrics(precision=precision, recall=recall, f1=f1)


def _label(finding: Finding) -> str:
    return finding.verdict.label if finding.verdict is not None else ""


def _matches(finding: Finding, label: EvalLabel, tolerance_s: float, threshold: int) -> bool:
    point = finding.point
    if point.start - tolerance_s <= label.end and point.end + tolerance_s >= label.start:
        return True
    return _similarity(finding, label) >= threshold


def _similarity(finding: Finding, label: EvalLabel) -> float:
    return fuzz.partial_ratio(normalize(finding.point.quote).text, normalize(label.quote).text)


def _ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def _f1(precision: float | None, recall: float | None) -> float | None:
    if precision is None or recall is None:
        return None
    if precision + recall == 0:
        return 0.0
    return 2 * precision * recall / (precision + recall)
