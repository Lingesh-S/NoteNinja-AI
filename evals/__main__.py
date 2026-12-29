"""uv run python -m evals run | report | timing | audio | transcription"""

from pathlib import Path
from typing import Annotated

import typer

from evals.audio import find_lectures, make_recordings
from evals.report import write_results_table
from evals.run import run_benchmark, run_timing
from evals.transcription import Measurement, measure, summary_table, write_measurements
from noteninja.sources.transcriber import SPEECH_MODELS

HERE = Path(__file__).resolve().parent
DATASET = HERE / "datasets" / "v0"
RESULTS = HERE / "results"
AUDIO = HERE / "audio-files"
EXAMPLE = HERE.parent / "examples" / "tcp-congestion"

app = typer.Typer(
    help="NoteNinja's evaluation harness.", no_args_is_help=True, add_completion=False
)


@app.command()
def run(
    model: Annotated[str, typer.Option("--model", help="Ollama model tag.")],
    dataset: Annotated[Path, typer.Option("--dataset", help="Dataset folder.")] = DATASET,
    seeds: Annotated[list[int] | None, typer.Option("--seed", help="Repeat for several.")] = None,
) -> None:
    """Review every case in the dataset and write a results file."""
    path = run_benchmark(dataset, model, seeds or [1, 2, 3], RESULTS)
    typer.echo(f"Wrote {path}")


@app.command()
def report() -> None:
    """Regenerate evals/RESULTS.md from the results files."""
    write_results_table(RESULTS, HERE / "RESULTS.md")
    typer.echo(f"Wrote {HERE / 'RESULTS.md'}")


@app.command()
def timing(
    model: Annotated[str, typer.Option("--model", help="Ollama model tag.")],
    dataset: Annotated[Path, typer.Option("--dataset", help="Dataset folder.")] = DATASET,
) -> None:
    """Time one review of a lecture at least an hour long."""
    path = run_timing(dataset, model, RESULTS)
    typer.echo(f"Wrote {path}")


@app.command()
def audio() -> None:
    """Make spoken versions of the lectures, clean and noisy. Downloads a voice the first time."""
    for path in make_recordings(find_lectures(DATASET, EXAMPLE), AUDIO):
        typer.echo(f"Wrote {path}")


@app.command()
def transcription(
    model: Annotated[list[str] | None, typer.Option("--model", help="Repeat for several.")] = None,
    best: Annotated[
        str, typer.Option("--best", help="Model to also test on the CPU and with course terms.")
    ] = "large-v3-turbo",
) -> None:
    """Measure the speech models on the recordings made by the audio command."""
    lectures = find_lectures(DATASET, EXAMPLE)
    rows: list[Measurement] = []
    runs = [measure(lectures, AUDIO, name) for name in model or SPEECH_MODELS]
    runs.append(measure(lectures, AUDIO, best, vocabulary=True))
    runs.append(measure(lectures[-1:], AUDIO, best, device="cpu", noise=[False]))
    for run in runs:
        for row in run:
            rows.append(row)
            typer.echo(row)
    typer.echo(f"Wrote {write_measurements(rows, RESULTS)}")
    typer.echo(summary_table(rows))


app()
