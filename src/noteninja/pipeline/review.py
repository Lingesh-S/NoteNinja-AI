"""The whole review: read, window, extract, compare, check and rank."""

import time
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from noteninja import __version__
from noteninja.cache import Cache
from noteninja.config import Settings
from noteninja.domain import Finding, Review, ReviewMeta, ReviewStats, TranscriptionInfo
from noteninja.errors import AudioUnavailableError, InputError, ModelUnavailableError
from noteninja.llm.client import LLMClient
from noteninja.notes import read_notes
from noteninja.pipeline.compare import compare_points
from noteninja.pipeline.extract import extract_points
from noteninja.pipeline.rank import rank_findings
from noteninja.pipeline.verify import check_verdict
from noteninja.pipeline.windowing import make_windows
from noteninja.prompts import load_prompt
from noteninja.sources import is_recording, read_lecture, transcribe_lecture
from noteninja.sources.transcriber import Transcriber

type ProgressCallback = Callable[[str, int, int], None]


def run_review(
    lecture_path: Path,
    notes_path: Path,
    client: LLMClient,
    cache: Cache,
    settings: Settings,
    *,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    timer: Callable[[], float] = time.perf_counter,
    on_progress: ProgressCallback | None = None,
    transcriber: Transcriber | None = None,
) -> Review:
    """Review the notes against the lecture.

    Inputs are read first, since that's cheap and catches typos in paths. The model is checked
    next, before any model work starts. A recording is transcribed after both, because that takes
    minutes, and only once the review's own model has left the GPU.
    """
    timings: dict[str, float] = {}
    started = timer()
    recording = is_recording(lecture_path)
    if recording and not lecture_path.is_file():
        raise InputError(f"Can't find {lecture_path}.")
    transcript = None if recording else read_lecture(lecture_path)
    notes = read_notes(notes_path)
    timings["read"] = timer() - started

    if transcript is None:
        if transcriber is None:
            raise AudioUnavailableError("Recordings can't be reviewed without a transcriber.")
        transcriber.check()
    info = client.describe()

    transcription: TranscriptionInfo | None = None
    if transcript is None:
        assert transcriber is not None  # checked above
        started = timer()
        transcript, transcription = transcribe_lecture(
            lecture_path,
            transcriber,
            cache,
            settings,
            before_run=client.release,
            on_progress=_stage(on_progress, "transcribe"),
        )
        timings["transcribe"] = timer() - started
    windows = make_windows(transcript, settings.window_seconds, settings.overlap_seconds)

    started = timer()
    extraction = extract_points(
        transcript, windows, client, cache, settings, on_progress=_stage(on_progress, "extract")
    )
    timings["extract"] = timer() - started
    if len(extraction.failed_windows) == len(windows):
        raise ModelUnavailableError(f"Every model call failed. Last error: {extraction.last_error}")

    started = timer()
    comparison = compare_points(
        extraction.points,
        notes,
        client,
        cache,
        settings,
        on_progress=_stage(on_progress, "compare"),
    )
    timings["compare"] = timer() - started

    started = timer()
    findings: list[Finding] = []
    for point in extraction.points:
        verdict = comparison.verdicts.get(point.id)
        if verdict is None:
            findings.append(
                Finding(point=point, verdict=None, placement="unchecked", score=0, checks=())
            )
        else:
            findings.append(check_verdict(point, verdict, notes, settings.quote_match_threshold))
    ranked = rank_findings(findings, settings.max_findings)
    timings["check"] = timer() - started

    dropped = Counter(extraction.dropped)
    for finding in ranked:
        if finding.placement == "dropped":
            dropped[_drop_reason(finding)] += 1
    labels = Counter(
        finding.verdict.label
        for finding in ranked
        if finding.verdict is not None and finding.placement != "dropped"
    )
    failed = set(extraction.failed_windows)
    stats = ReviewStats(
        points_extracted=extraction.extracted,
        points_kept=len(extraction.points),
        duplicates_removed=extraction.duplicates_removed,
        dropped=dict(dropped),
        labels=dict(labels),
        unjudged=comparison.unjudged,
        failed_windows=extraction.failed_windows,
        failed_batches=comparison.failed_batches,
        failed_ranges=tuple((w.start, w.end) for w in windows if w.id in failed),
        prompt_tokens=extraction.prompt_tokens + comparison.prompt_tokens,
        output_tokens=extraction.output_tokens + comparison.output_tokens,
    )
    meta = ReviewMeta(
        noteninja_version=__version__,
        created_at=clock(),
        lecture=transcript.source,
        notes=notes.source,
        lecture_sha256=transcript.sha256,
        notes_sha256=notes.sha256,
        model=info,
        prompts={"extract": load_prompt("extract").id, "compare": load_prompt("compare").id},
        settings=settings.model_dump(mode="json", exclude={"cache_dir"}),
        timings=timings,
        transcription=transcription,
    )
    return Review(meta=meta, notes=notes, findings=ranked, stats=stats)


def _stage(on_progress: ProgressCallback | None, stage: str) -> Callable[[int, int], None] | None:
    if on_progress is None:
        return None
    callback = on_progress

    def report(done: int, total: int) -> None:
        callback(stage, done, total)

    return report


def _drop_reason(finding: Finding) -> str:
    for check in finding.checks:
        if check.name == "evidence_present" and not check.passed:
            return "no_evidence"
    return "notes_quote_mismatch"
