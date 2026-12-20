"""Running the benchmark: every case, for one model and several seeds."""

import json
import statistics
import tempfile
import time
from collections.abc import Callable, Sequence
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import Any

from evals.dataset import load_dataset
from evals.long_lecture import concatenate_notes, concatenate_vtt, parts_for
from evals.scoring import CaseScore, score_case, summarize
from noteninja.cache import Cache
from noteninja.cli import make_client
from noteninja.config import Settings
from noteninja.domain import Review
from noteninja.errors import NoteNinjaError
from noteninja.llm.client import LLMClient
from noteninja.pipeline.review import run_review
from noteninja.sources import read_lecture

ClientFactory = Callable[[Settings], LLMClient]


def run_benchmark(
    dataset_root: Path,
    model: str,
    seeds: Sequence[int],
    out_dir: Path,
    *,
    client_factory: ClientFactory = make_client,
    cache_root: Path | None = None,
    today: date | None = None,
    timer: Callable[[], float] = time.perf_counter,
) -> Path:
    """Review every case once per seed, score the results and write them as JSON.

    Each seed starts from an empty cache. A lecture's variants then reuse its cached extraction,
    which keeps their comparison fair but makes them quick, so the speed figure comes only from
    each lecture's first ("cold") review. A case that fails is recorded with its error and
    scored as finding nothing, and the run goes on.
    """
    cases = load_dataset(dataset_root)
    with tempfile.TemporaryDirectory(prefix="noteninja-eval-") as scratch:
        root = cache_root or Path(scratch)
        rows: list[dict[str, Any]] = []
        per_seed: list[dict[str, Any]] = []
        digest = ""
        for seed in seeds:
            settings = Settings(model=model, seed=seed, cache_dir=root / f"seed-{seed}")
            client = client_factory(settings)
            digest = client.describe().digest
            scores: list[CaseScore] = []
            seconds = minutes = checked = failed = 0.0
            started_lectures: set[str] = set()
            for case in cases:
                cold = case.lecture_id not in started_lectures
                started_lectures.add(case.lecture_id)
                lecture_minutes = read_lecture(case.lecture_path).segments[-1].end / 60
                started = timer()
                review: Review | None = None
                error: str | None = None
                try:
                    review = run_review(
                        case.lecture_path,
                        case.notes_path,
                        client,
                        Cache(settings.cache_dir),
                        settings,
                    )
                except NoteNinjaError as problem:
                    error = str(problem)
                elapsed = timer() - started
                score = score_case(review.findings if review else (), case.labels)
                scores.append(score)
                if review is not None:
                    case_checked, case_failed = _checks(review)
                    checked += case_checked
                    failed += case_failed
                    if cold:
                        seconds += elapsed
                        minutes += lecture_minutes
                rows.append(
                    {
                        "lecture_id": case.lecture_id,
                        "variant": case.variant,
                        "seed": seed,
                        **asdict(score),
                        "cold": cold,
                        "error": error,
                        "seconds": round(elapsed, 2),
                        "lecture_minutes": round(lecture_minutes, 2),
                        "prompt_tokens": review.stats.prompt_tokens if review else 0,
                        "output_tokens": review.stats.output_tokens if review else 0,
                    }
                )
            metrics = summarize(scores)
            per_seed.append(
                {
                    "metrics": asdict(metrics),
                    "evidence_pass_rate": 1 - failed / checked if checked else None,
                    "seconds_per_lecture_minute": seconds / minutes if minutes else None,
                }
            )

    result = {
        "model": model,
        "digest": digest,
        "date": (today or date.today()).isoformat(),
        "dataset": dataset_root.name,
        "seeds": list(seeds),
        "cases": rows,
        "metrics": {
            name: {
                kind: _spread([seed["metrics"][name][kind] for seed in per_seed])
                for kind in per_seed[0]["metrics"][name]
            }
            for name in ("precision", "recall", "f1")
        },
        "evidence_pass_rate": _spread([seed["evidence_pass_rate"] for seed in per_seed]),
        "seconds_per_lecture_minute": _spread(
            [seed["seconds_per_lecture_minute"] for seed in per_seed]
        ),
        "failed_cases": sum(1 for row in rows if row["error"]),
        "tokens": {
            "prompt": sum(row["prompt_tokens"] for row in rows),
            "output": sum(row["output_tokens"] for row in rows),
        },
    }
    return _write(out_dir, f"{result['date']}-{_slug(model)}.json", result)


def run_timing(
    dataset_root: Path,
    model: str,
    out_dir: Path,
    *,
    target_seconds: float = 3600.0,
    client_factory: ClientFactory = make_client,
    today: date | None = None,
) -> Path:
    """Time one review of a lecture at least an hour long, from an empty cache."""
    lectures = sorted(path / "lecture.vtt" for path in dataset_root.iterdir() if path.is_dir())
    parts = parts_for(lectures, target_seconds)
    with tempfile.TemporaryDirectory(prefix="noteninja-timing-") as scratch:
        folder = Path(scratch)
        lecture = folder / "lecture.vtt"
        notes = folder / "notes.md"
        lecture.write_text(concatenate_vtt(lectures, target_seconds), encoding="utf-8")
        notes.write_text(
            concatenate_notes([part.parent / "reference.md" for part in parts]), encoding="utf-8"
        )
        settings = Settings(model=model, cache_dir=folder / "cache")
        client = client_factory(settings)
        started = time.perf_counter()
        review = run_review(lecture, notes, client, Cache(settings.cache_dir), settings)
        elapsed = time.perf_counter() - started
        lecture_minutes = read_lecture(lecture).segments[-1].end / 60
    result = {
        "model": model,
        "digest": review.meta.model.digest,
        "date": (today or date.today()).isoformat(),
        "lecture_minutes": round(lecture_minutes, 1),
        "seconds": round(elapsed, 1),
        "minutes_per_lecture_hour": round(elapsed / lecture_minutes, 2),
        "timings": review.meta.timings,
        "tokens": {"prompt": review.stats.prompt_tokens, "output": review.stats.output_tokens},
    }
    return _write(out_dir, f"{result['date']}-{_slug(model)}-timing.json", result)


def _checks(review: Review) -> tuple[int, int]:
    """How many evidence checks ran (quotes and verdicts) and how many failed."""
    judged = sum(1 for finding in review.findings if finding.verdict is not None)
    checked = review.stats.points_extracted + judged
    return checked, sum(review.stats.dropped.values())


def _spread(values: Sequence[float | None]) -> dict[str, float | None]:
    present = [value for value in values if value is not None]
    if not present:
        return {"mean": None, "min": None, "max": None}
    return {
        "mean": round(statistics.fmean(present), 4),
        "min": round(min(present), 4),
        "max": round(max(present), 4),
    }


def _slug(model: str) -> str:
    return model.replace(":", "-").replace("/", "-")


def _write(out_dir: Path, name: str, data: dict[str, Any]) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / name
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
    return path
