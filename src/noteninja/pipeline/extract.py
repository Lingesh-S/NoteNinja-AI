"""Step 1: ask the model for the teaching points in each window, then locate their quotes."""

from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from pydantic import ValidationError

from noteninja.cache import Cache
from noteninja.config import Settings
from noteninja.domain import TeachingPoint, Transcript, Window
from noteninja.errors import ModelOutputError
from noteninja.llm.client import GenerationRequest, LLMClient
from noteninja.llm.schemas import ExtractionResult
from noteninja.pipeline.verify import MIN_QUOTE_WORDS, dedupe_points, locate_quote
from noteninja.prompts import load_prompt
from noteninja.text import word_count


@dataclass(frozen=True)
class ExtractionOutcome:
    """Located, de-duplicated teaching points, plus what was dropped and what failed."""

    points: tuple[TeachingPoint, ...]
    extracted: int
    duplicates_removed: int
    dropped: dict[str, int]
    failed_windows: tuple[int, ...]
    prompt_tokens: int
    output_tokens: int
    last_error: str | None = None


def extract_points(
    transcript: Transcript,
    windows: Sequence[Window],
    client: LLMClient,
    cache: Cache,
    settings: Settings,
    on_progress: Callable[[int, int], None] | None = None,
) -> ExtractionOutcome:
    """Run extraction for every window. A window whose reply stays invalid is skipped."""
    prompt = load_prompt("extract")
    info = client.describe()
    points: list[TeachingPoint] = []
    dropped: Counter[str] = Counter()
    failed: list[int] = []
    last_error: str | None = None
    extracted = prompt_tokens = output_tokens = 0

    for done, window in enumerate(windows, start=1):
        key = Cache.key(
            {
                "stage": "extract",
                "prompt": prompt.id,
                "model": info.name,
                "digest": info.digest,
                "seed": settings.seed,
                "num_ctx": settings.context_tokens,
                "think": False,
                "text": window.text,
            }
        )
        result = _cached(cache, key)
        if result is None:
            request = GenerationRequest(
                system=prompt.system, prompt=prompt.render(window_text=window.text), think=False
            )
            try:
                generation = client.generate(request, ExtractionResult)
            except ModelOutputError as error:
                failed.append(window.id)
                last_error = str(error)
                if on_progress:
                    on_progress(done, len(windows))
                continue
            result = generation.value
            prompt_tokens += generation.prompt_tokens
            output_tokens += generation.output_tokens
            cache.put("extract", key, result.model_dump(mode="json"))

        for number, item in enumerate(result.points):
            extracted += 1
            if word_count(item.quote) < MIN_QUOTE_WORDS:
                dropped["quote_too_short"] += 1
                continue
            match = locate_quote(item.quote, window, transcript, settings.quote_match_threshold)
            if match is None:
                dropped["quote_not_found"] += 1
                continue
            points.append(
                TeachingPoint(
                    id=f"w{window.id}-p{number}",
                    window_id=window.id,
                    summary=item.summary,
                    quote=match.text,
                    key_terms=tuple(item.key_terms),
                    importance=item.importance,
                    start=match.start,
                    end=match.end,
                    quote_score=match.score,
                    span=match.span,
                )
            )
        if on_progress:
            on_progress(done, len(windows))

    kept, removed = dedupe_points(points)
    return ExtractionOutcome(
        points=kept,
        extracted=extracted,
        duplicates_removed=removed,
        dropped=dict(dropped),
        failed_windows=tuple(failed),
        prompt_tokens=prompt_tokens,
        output_tokens=output_tokens,
        last_error=last_error,
    )


def _cached(cache: Cache, key: str) -> ExtractionResult | None:
    stored = cache.get("extract", key)
    if stored is None:
        return None
    try:
        return ExtractionResult.model_validate(stored)
    except ValidationError:
        return None  # written by an older schema: ask the model again
