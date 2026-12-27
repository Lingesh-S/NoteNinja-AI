"""The command line: noteninja review, doctor and cache clear."""

import platform
from pathlib import Path
from typing import Annotated, Any, NoReturn
from urllib.parse import urlparse

import typer
from pydantic import ValidationError
from rich.console import Console
from rich.progress import BarColumn, MofNCompleteColumn, Progress, TaskID, TextColumn

from noteninja import __version__
from noteninja.cache import Cache
from noteninja.config import Settings
from noteninja.domain import Review
from noteninja.errors import InputError, NoteNinjaError
from noteninja.llm.client import LLMClient
from noteninja.llm.ollama_client import OllamaClient
from noteninja.pipeline.review import run_review
from noteninja.report import render_json, render_markdown

app = typer.Typer(
    name="noteninja",
    help="Review your lecture notes against the lecture, locally, with open models.",
    no_args_is_help=True,
    add_completion=False,
)
cache_app = typer.Typer(help="Manage cached model results.", no_args_is_help=True)
app.add_typer(cache_app, name="cache")

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
_STAGES = {"extract": "Finding teaching points", "compare": "Checking your notes"}


def make_client(settings: Settings) -> LLMClient:
    """The model client for a run. Tests replace this with a fake."""
    return OllamaClient(settings)


def _show_version(value: bool) -> None:
    if value:
        typer.echo(__version__)
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option(
            "--version", callback=_show_version, is_eager=True, help="Print the version and exit."
        ),
    ] = False,
) -> None:
    """NoteNinja compares your notes with the lecture and shows what you missed."""


@app.command()
def review(
    lecture: Annotated[
        Path, typer.Argument(help="Lecture captions or transcript (.vtt, .srt or .txt).")
    ],
    notes: Annotated[Path, typer.Argument(help="Your notes (.md, .txt, .docx or .pdf).")],
    out: Annotated[
        Path | None, typer.Option("--out", help="Where to write the Markdown review.")
    ] = None,
    json_out: Annotated[
        Path | None, typer.Option("--json", help="Where to write the JSON review.")
    ] = None,
    model: Annotated[str | None, typer.Option("--model", help="Ollama model tag to use.")] = None,
    max_findings: Annotated[
        int | None,
        typer.Option("--max-findings", min=1, help="How many findings the main list shows."),
    ] = None,
    no_cache: Annotated[
        bool, typer.Option("--no-cache", help="Don't read or write cached results.")
    ] = False,
) -> None:
    """Review NOTES against LECTURE and write a Markdown and a JSON report."""
    settings = _load_settings(model=model, max_findings=max_findings)
    _remote_notice(settings)
    client = make_client(settings)
    cache = Cache(settings.cache_dir, enabled=not no_cache)
    console = Console(stderr=True)
    try:
        with Progress(
            TextColumn("{task.description}"),
            BarColumn(),
            MofNCompleteColumn(),
            console=console,
            transient=True,
        ) as progress:
            tasks: dict[str, TaskID] = {}

            def on_progress(stage: str, done: int, total: int) -> None:
                if stage not in tasks:
                    tasks[stage] = progress.add_task(_STAGES.get(stage, stage), total=total)
                progress.update(tasks[stage], completed=done, total=total)

            result = run_review(lecture, notes, client, cache, settings, on_progress=on_progress)
    except NoteNinjaError as error:
        _fail(error)

    markdown_path = out or Path(f"{notes.stem}.review.md")
    json_path = json_out or Path(f"{notes.stem}.review.json")
    _write(markdown_path, render_markdown(result))
    _write(json_path, render_json(result))
    _print_summary(result, markdown_path, json_path)
    if cache.write_error:
        typer.echo(f"Warning: results weren't cached: {cache.write_error}", err=True)


@app.command()
def doctor() -> None:
    """Check that Ollama is running and the model is pulled."""
    settings = _load_settings()
    typer.echo(f"Python {platform.python_version()}")
    try:
        info = make_client(settings).describe()
    except NoteNinjaError as error:
        typer.echo(f"Model {settings.model} at {settings.ollama_host}: not ready")
        _fail(error)
    typer.echo(f"Ollama at {settings.ollama_host}: reachable")
    typer.echo(f"Model {info.name}: pulled (digest {info.digest[:12]})")
    typer.echo("Ready to review.")


@cache_app.command("clear")
def cache_clear() -> None:
    """Delete every cached model result."""
    removed = Cache(_load_settings().cache_dir).clear()
    typer.echo(f"Removed {_plural(removed, 'cached result')}.")


def _load_settings(**overrides: Any) -> Settings:
    values = {name: value for name, value in overrides.items() if value is not None}
    try:
        return Settings(**values)
    except ValidationError as error:
        problems = "; ".join(
            f"{'.'.join(str(part) for part in item['loc'])}: {item['msg']}"
            for item in error.errors()
        )
        typer.echo(f"Error: invalid setting: {problems}", err=True)
        raise typer.Exit(code=1) from error


def _remote_notice(settings: Settings) -> None:
    address = settings.ollama_host
    hostname = urlparse(address if "://" in address else f"http://{address}").hostname
    if hostname not in _LOCAL_HOSTS:
        typer.echo(f"Note: sending lecture and notes text to Ollama at {address}.", err=True)


def _write(path: Path, text: str) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    except OSError as error:
        typer.echo(f"Error: can't write {path}: {error.strerror or error}", err=True)
        raise typer.Exit(code=1) from error


def _print_summary(result: Review, markdown_path: Path, json_path: Path) -> None:
    stats, labels = result.stats, result.stats.labels
    main_count = sum(1 for finding in result.findings if finding.placement == "main")
    typer.echo(
        f"{_plural(stats.points_kept, 'teaching point')}: "
        f"{labels.get('covered', 0)} covered, {labels.get('partial', 0)} partial, "
        f"{labels.get('missed', 0)} missed, {labels.get('conflict', 0)} conflict."
    )
    typer.echo(f"{_plural(main_count, 'finding')} in the main list.")
    failed = len(stats.failed_windows) + len(stats.failed_batches)
    if failed:
        typer.echo(
            f"Warning: {_plural(failed, 'model call')} failed; "
            'those parts are listed under "Not checked".',
            err=True,
        )
    typer.echo(f"Review written to {markdown_path} and {json_path}")


def _fail(error: NoteNinjaError) -> NoReturn:
    typer.echo(f"Error: {error}", err=True)
    raise typer.Exit(code=1 if isinstance(error, InputError) else 2)


def _plural(count: int, noun: str) -> str:
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"
