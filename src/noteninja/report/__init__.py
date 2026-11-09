"""Review reports: Markdown for people, JSON for tools."""

from noteninja.report.json import load_review, render_json
from noteninja.report.markdown import format_time, render_markdown

__all__ = ["format_time", "load_review", "render_json", "render_markdown"]
