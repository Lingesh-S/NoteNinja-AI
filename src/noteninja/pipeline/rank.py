"""Step 4: scoring findings and deciding which ones the main list shows."""

from collections.abc import Sequence

from noteninja.domain import Finding, Importance, Label, Placement

SEVERITY = {"conflict": 3, "missed": 2, "partial": 1, "covered": 0}
IMPORTANCE_WEIGHT = {"high": 3, "medium": 2, "low": 1}
_MIN_MAIN_SCORE = 2
_ORDER: tuple[Placement, ...] = (
    "main",
    "worth_a_check",
    "lower_priority",
    "covered",
    "unchecked",
    "dropped",
)


def score(label: Label, importance: Importance) -> int:
    """Severity times importance: a high-importance conflict scores 9, a low partial 1."""
    return SEVERITY[label] * IMPORTANCE_WEIGHT[importance]


def rank_findings(findings: Sequence[Finding], max_findings: int) -> tuple[Finding, ...]:
    """Score findings and give each its final placement, in report order.

    The top `max_findings` with a score of at least 2 form the main list, sorted by score and
    then time. The rest of the checked findings are "lower priority".
    """
    groups: dict[Placement, list[Finding]] = {name: [] for name in _ORDER}
    contenders: list[Finding] = []
    for finding in findings:
        if finding.verdict is not None:
            new_score = score(finding.verdict.label, finding.point.importance)
            finding = finding.model_copy(update={"score": new_score})
        if finding.placement != "main":
            groups[finding.placement].append(finding)
        elif finding.verdict is not None and finding.verdict.label == "covered":
            groups["covered"].append(finding.model_copy(update={"placement": "covered"}))
        else:
            contenders.append(finding)

    contenders.sort(key=lambda f: (-f.score, f.point.start))
    for position, finding in enumerate(contenders):
        in_main = position < max_findings and finding.score >= _MIN_MAIN_SCORE
        placement: Placement = "main" if in_main else "lower_priority"
        groups[placement].append(finding.model_copy(update={"placement": placement}))

    for name in ("worth_a_check", "covered", "unchecked", "dropped"):
        groups[name].sort(key=lambda f: f.point.start)
    return tuple(finding for name in _ORDER for finding in groups[name])
