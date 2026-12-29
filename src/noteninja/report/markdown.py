"""The Markdown report: a short, ranked review for people."""

import re

from noteninja.domain import Finding, Notes, Review
from noteninja.notes.places import place

_SECTIONS = {
    "main": "Main findings",
    "worth_a_check": "Worth a check",
    "lower_priority": "Lower priority",
}
_LIST_MARKER = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
_HEADING_MARKER = re.compile(r"^#{1,6}\s+")


def format_time(seconds: float) -> str:
    """Seconds as m:ss, or h:mm:ss from an hour on: 1421 -> "23:41", 3723 -> "1:02:03"."""
    hours, rest = divmod(int(seconds), 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def render_markdown(review: Review) -> str:
    """Render the review: header, summary, ranked findings, then what wasn't checked."""
    meta = review.meta
    lines = [
        f"# NoteNinja review: {meta.notes}",
        "",
        f"- Lecture: `{meta.lecture}` · Notes: `{meta.notes}`",
        f"- Model: `{meta.model.name}` (digest `{meta.model.digest[:12]}`)"
        f" · Created: {meta.created_at.isoformat()}",
    ]
    if meta.transcription:
        lines.append(
            f"- Transcribed on this computer with `{meta.transcription.model}`. It can mishear "
            "words, so listen to the moment before you correct a note."
        )
    if review.notes.unread:
        lines.append(
            f"- Not read from your notes: {', '.join(review.notes.unread)}. "
            "Points written there may show as missed."
        )
    lines += ["", _summary(review), ""]
    for placement, title in _SECTIONS.items():
        group = [f for f in review.findings if f.placement == placement]
        if group:
            lines += [f"## {title}", ""]
            for finding in group:
                lines += _finding_block(finding, review.notes)

    not_checked = [
        f"- {_span(f)}: {f.point.summary} (the model gave no verdict)"
        for f in review.findings
        if f.placement == "unchecked"
    ]
    not_checked += [
        f"- {format_time(start)}-{format_time(end)}: the model failed on this part of the lecture"
        for start, end in review.stats.failed_ranges
    ]
    if not_checked:
        lines += ["## Not checked", "", *not_checked, ""]

    covered = [f for f in review.findings if f.placement == "covered"]
    if covered:
        lines += [f"<details><summary>Covered points ({len(covered)})</summary>", ""]
        lines += [f"- {_span(f)}: {f.point.summary}" for f in covered]
        lines += ["", "</details>", ""]
    return "\n".join(lines).rstrip("\n") + "\n"


def _summary(review: Review) -> str:
    stats = review.stats
    counts = ", ".join(
        f"{stats.labels.get(label, 0)} {label}"
        for label in ("covered", "partial", "missed", "conflict")
    )
    text = (
        f"**{_plural(stats.points_kept, 'teaching point')}:** {counts}. "
        f"{_plural(sum(stats.dropped.values()), 'finding')} dropped by checks."
    )
    unchecked = len(stats.unjudged)
    if unchecked:
        text += f" {unchecked} not checked."
    return text


def _finding_block(finding: Finding, notes: Notes) -> list[str]:
    verdict = finding.verdict
    if verdict is None:
        return []
    block = [
        f"### {verdict.label.upper()} · {finding.point.importance} importance · {_span(finding)}",
        "",
        f'- Lecture: "{finding.point.quote}"',
        f"- Your notes: {_notes_part(finding, notes)}",
    ]
    suggestion = _suggestion(finding, notes)
    if suggestion:
        block.append(f"- Suggested: {suggestion}")
    block += [f"- Why: {verdict.explanation}", ""]
    return block


def _notes_part(finding: Finding, notes: Notes) -> str:
    verdict = finding.verdict
    if verdict is None:
        return "nothing found"
    if finding.placement == "worth_a_check":
        detail = next((c.detail for c in finding.checks if c.name == "absence_check"), "")
        return f"{detail}; check whether they cover this point"
    if verdict.label == "missed":
        section = _section(notes, verdict.fix_anchor_line)
        if section is None:
            return "nothing found"
        title, first, last = section
        return f'nothing in "{title}"{_extent(notes, first, last)}'
    quoted = [f'{place(notes, n)}: "{_display(notes, n)}"' for n in verdict.note_lines]
    return "; ".join(quoted) if quoted else "nothing found"


def _suggestion(finding: Finding, notes: Notes) -> str | None:
    verdict = finding.verdict
    if verdict is None or not verdict.suggested_fix:
        return None
    fix = verdict.suggested_fix
    if verdict.label == "missed":
        anchor = verdict.fix_anchor_line
        return f'{_after(notes, anchor)}: "{fix}"' if anchor else f'"{fix}"'
    target = verdict.fix_anchor_line or (verdict.note_lines[0] if verdict.note_lines else None)
    return f'{place(notes, target)}: "{fix}"' if target else f'"{fix}"'


def _after(notes: Notes, number: int) -> str:
    """Where to add a line. A page or a heading alone is too vague, so quote the line before."""
    where = place(notes, number)
    if where.startswith("line "):
        return f"after {where}"
    return f'{where}, after "{_display(notes, number)}"'


def _extent(notes: Notes, first: int, last: int) -> str:
    """The lines or pages a section covers, such as " (lines 6-8)" or " (page 2)"."""
    start, end = notes.lines[first - 1].page, notes.lines[last - 1].page
    if start is not None and end is not None:
        return f" (page {start})" if start == end else f" (pages {start}-{end})"
    return "" if notes.numbering == "paragraph" else f" (lines {first}-{last})"


def _section(notes: Notes, number: int | None) -> tuple[str, int, int] | None:
    """The heading a line sits under, and the run of lines that share that heading."""
    if number is None or not 1 <= number <= len(notes.lines):
        return None
    path = notes.lines[number - 1].heading_path
    if not path:
        return None
    first = last = number
    while first > 1 and notes.lines[first - 2].heading_path == path:
        first -= 1
    while last < len(notes.lines) and notes.lines[last].heading_path == path:
        last += 1
    return path[-1], first, last


def _display(notes: Notes, number: int) -> str:
    """A note line as shown in the report, without its list marker.

    In Word and PDF notes the Markdown heading marker is NoteNinja's own, so it goes too.
    """
    line = notes.lines[number - 1]
    text = _LIST_MARKER.sub("", line.text).strip()
    if notes.numbering == "paragraph" or line.page is not None:
        text = _HEADING_MARKER.sub("", text)
    return text


def _span(finding: Finding) -> str:
    return f"{format_time(finding.point.start)}-{format_time(finding.point.end)}"


def _plural(count: int, noun: str) -> str:
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"
