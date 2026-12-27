"""Step 2: ask the model how the notes cover each teaching point."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from pydantic import ValidationError

from noteninja.cache import Cache
from noteninja.config import Settings
from noteninja.domain import Notes, TeachingPoint, Verdict
from noteninja.errors import ModelOutputError, NotesTooLongError
from noteninja.llm.client import GenerationRequest, LLMClient
from noteninja.llm.schemas import ComparisonResult
from noteninja.prompts import load_prompt
from noteninja.text import estimate_tokens

MAX_POINTS_PER_BATCH = 20
MAX_POINT_TOKENS_PER_BATCH = 4000


@dataclass(frozen=True)
class ComparisonOutcome:
    """Verdicts by point id, the points left without one, and the batches that failed."""

    verdicts: dict[str, Verdict]
    unjudged: tuple[str, ...]
    failed_batches: tuple[int, ...]
    prompt_tokens: int
    output_tokens: int


def render_notes(notes: Notes) -> str:
    """The notes as numbered lines, such as "L42: timeout -> cwnd halves"."""
    return "\n".join(f"L{line.number}: {line.text}" for line in notes.lines)


def render_points(points: Sequence[TeachingPoint]) -> str:
    """One line per point: id | summary | "quote"."""
    return "\n".join(_point_line(point) for point in points)


def batch_points(points: Sequence[TeachingPoint]) -> tuple[tuple[TeachingPoint, ...], ...]:
    """Split points into batches of at most 20 points and about 4000 tokens."""
    batches: list[tuple[TeachingPoint, ...]] = []
    current: list[TeachingPoint] = []
    tokens = 0
    for point in points:
        cost = estimate_tokens(_point_line(point))
        full = len(current) >= MAX_POINTS_PER_BATCH or tokens + cost > MAX_POINT_TOKENS_PER_BATCH
        if current and full:
            batches.append(tuple(current))
            current, tokens = [], 0
        current.append(point)
        tokens += cost
    if current:
        batches.append(tuple(current))
    return tuple(batches)


def compare_points(
    points: Sequence[TeachingPoint],
    notes: Notes,
    client: LLMClient,
    cache: Cache,
    settings: Settings,
    on_progress: Callable[[int, int], None] | None = None,
) -> ComparisonOutcome:
    """Judge every point against the whole notes, one batch of points per model call."""
    rendered_notes = render_notes(notes)
    size, limit = estimate_tokens(rendered_notes), settings.context_tokens // 2
    if size > limit:
        raise NotesTooLongError(
            f"Your notes are about {size} tokens; the limit is {limit}. "
            "Split them by lecture and try again."
        )
    if not points:
        return ComparisonOutcome({}, (), (), 0, 0)

    prompt = load_prompt("compare")
    info = client.describe()
    batches = batch_points(points)
    verdicts: dict[str, Verdict] = {}
    unjudged: list[str] = []
    failed: list[int] = []
    prompt_tokens = output_tokens = 0

    for number, batch in enumerate(batches):
        key = Cache.key(
            {
                "stage": "compare",
                "prompt": prompt.id,
                "model": info.name,
                "digest": info.digest,
                "seed": settings.seed,
                "num_ctx": settings.context_tokens,
                "think": False,
                # The lines, not the file: a better Word or PDF reader changes only the lines.
                "notes": rendered_notes,
                "points": [[p.id, p.summary, p.quote] for p in batch],
            }
        )
        result = _cached(cache, key)
        if result is None:
            request = GenerationRequest(
                system=prompt.system,
                prompt=prompt.render(notes=rendered_notes, points=render_points(batch)),
                think=False,
            )
            try:
                generation = client.generate(request, ComparisonResult)
            except ModelOutputError:
                failed.append(number)
                unjudged.extend(point.id for point in batch)
                if on_progress:
                    on_progress(number + 1, len(batches))
                continue
            result = generation.value
            prompt_tokens += generation.prompt_tokens
            output_tokens += generation.output_tokens
            cache.put("compare", key, result.model_dump(mode="json"))

        ids = {point.id for point in batch}
        for item in result.verdicts:
            if item.point_id in ids and item.point_id not in verdicts:
                verdicts[item.point_id] = Verdict(
                    point_id=item.point_id,
                    label=item.label,
                    note_lines=tuple(item.note_lines),
                    notes_quote=item.notes_quote,
                    explanation=item.explanation,
                    suggested_fix=item.suggested_fix,
                    fix_anchor_line=item.fix_anchor_line,
                )
        unjudged.extend(point.id for point in batch if point.id not in verdicts)
        if on_progress:
            on_progress(number + 1, len(batches))

    return ComparisonOutcome(
        verdicts=verdicts,
        unjudged=tuple(unjudged),
        failed_batches=tuple(failed),
        prompt_tokens=prompt_tokens,
        output_tokens=output_tokens,
    )


def _point_line(point: TeachingPoint) -> str:
    return f'{point.id} | {point.summary} | "{point.quote}"'


def _cached(cache: Cache, key: str) -> ComparisonResult | None:
    stored = cache.get("compare", key)
    if stored is None:
        return None
    try:
        return ComparisonResult.model_validate(stored)
    except ValidationError:
        return None  # written by an older schema: ask the model again
