"""uv run python -m evals run | report | timing"""

from pathlib import Path
from typing import Annotated

import typer

from evals.report import write_results_table
from evals.run import run_benchmark, run_timing

HERE = Path(__file__).resolve().parent
DATASET = HERE / "datasets" / "v0"
RESULTS = HERE / "results"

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


app()
