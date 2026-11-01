# Phase 1 (MVP) implementation plan

> Work through the tasks in order. Each task ends with passing checks and one commit. Steps use checkboxes (`- [ ]`) for tracking.

**Goal:** one command, `noteninja review lecture.vtt notes.md`, turns lecture captions and Markdown or text notes into a verified review, fully offline. The default model is chosen from measured results.

**Architecture:** a typed Python package with a fixed pipeline: read, window, extract, locate quotes, compare, check, rank, report. The model only proposes; deterministic code verifies quotes, timestamps and line numbers. One `LLMClient` interface has an Ollama adapter and a fake for tests, and model outputs are cached by content hash.

**Tech stack:**
- Python 3.14, uv 0.13.6 with `uv_build`
- Pydantic 2.14, pydantic-settings 2.16, Typer 0.27, Rich 15
- ollama 0.6.3, webvtt-py 0.6.0, RapidFuzz 3.14
- pytest 9.2, pytest-cov 7.1, Hypothesis 6.170, Ruff 0.17.3, mypy 2.4 (strict), pre-commit 4.7
- GitHub Actions

**Spec:**
- [CONCEPT.md](../CONCEPT.md): what and why.
- [ARCHITECTURE.md](../ARCHITECTURE.md): how. Section numbers below (§) refer to it.
- [ROADMAP.md](../ROADMAP.md): the Phase 1 done criteria.

## Before you start

- **Branch:** `phase-1-mvp`. It's cut from `docs/concept` while PR #1 is open; rebase it onto `main` once that PR merges.
- **uv 0.13.6** must be installed. Ask the owner first, then use the pinned installer: `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/0.13.6/install.ps1 | iex"`.
- **Ollama 0.40.13** must be running with `qwen3.5:4b` pulled (it already is on the owner's laptop).
- **Task 21 downloads** `ministral-3:3b`, `phi4-mini` and `granite4:3b`, about 7.6 GB together. Ask first.
- **Commits:** one short lowercase line, no prefixes, no attribution.

## Global constraints

- **Python:**
  - `requires-python = ">=3.14"`, and `.python-version` contains `3.14`.
  - CI runs on `ubuntu-latest` and `windows-latest` with Python 3.14, plus Ubuntu with 3.15.
- **Runtime dependency floors:** `httpx>=0.28.1`, `ollama>=0.6.3`, `pydantic>=2.14.2`, `pydantic-settings>=2.16.2`, `rapidfuzz>=3.14.6`, `rich>=15.0.0`, `typer>=0.27.3`, `webvtt-py>=0.6.0`.
- **Dev dependency floors:** `hypothesis>=6.170.14`, `mypy>=2.4.1`, `pre-commit>=4.7.0`, `pytest>=9.2.0`, `pytest-cov>=7.1.0`, `ruff>=0.17.3`.
- **Build backend:** `uv_build>=0.13.6,<0.14`.
- **Models and network:**
  - Only Ollama with open-weight models: no paid APIs, no API keys, no telemetry.
  - The only network traffic goes to `NOTENINJA_OLLAMA_HOST`.
- **Every model call:**
  - temperature `0`;
  - seed from settings (default `7`);
  - `num_ctx` from settings (default `16384`);
  - thinking off for extraction and comparison.
- **Settings and defaults:** exactly as in §7. Task 2 repeats them.
- **Evidence:**
  - Timestamps come from located quotes, never from model output.
  - No finding reaches the main list without passing every check in §4.6.
- **Names:** package and CLI `noteninja`, version `0.1.0`.
- **Exit codes:** `0` means success, `1` bad input, `2` model runtime unavailable.
- **Quality gates for every task:** `uv run ruff check`, `uv run ruff format --check`, `uv run mypy`, `uv run pytest`. pytest enforces at least 85% coverage of `src/noteninja`.
- **Text files:** LF line endings, via `.gitattributes`. Inputs are read as UTF-8, and a BOM is allowed.

## Review focus

Five cases the spec implies that would hurt a real user. Each has a test in the task named.

1. **Auto-generated captions that repeat text across cues** (roll-up captions). Expect each phrase once, so findings are never duplicated. Task 5, `test_rollup_captions_deduplicated`.
2. **Notes saved on Windows:** UTF-8 with a BOM, CRLF line endings, or a non-UTF-8 encoding. Expect correct line numbers for the first two, and a clear "save it as UTF-8" error for the third. Task 6, `test_bom_and_crlf` and `test_non_utf8_notes`.
3. **Ollama not running, or the model not pulled.** Expect exit code 2 and the exact fix (`ollama serve` or `ollama pull qwen3.5:4b`), never a traceback. Task 10 `test_describe_*` and Task 16 `test_review_model_unavailable`.
4. **A model quote that paraphrases the lecture or copies the notes.** Expect it dropped and counted as `quote_not_found`, never shown with an invented timestamp. Task 12, `test_paraphrased_quote_dropped`.
5. **One very long caption block** (a minute or more in a single cue, common in uploaded transcripts). Expect it split into short segments, so windows stay near 240 s and timestamps stay precise. Task 5, `test_long_cue_is_split`.

## File map

| File | Responsibility | Task |
|---|---|---|
| `pyproject.toml`, `.python-version`, `.gitattributes`, `.pre-commit-config.yaml` | Project, tooling, line endings | 1 |
| `src/noteninja/__init__.py`, `__main__.py`, `py.typed` | Version, `python -m noteninja`, typing marker | 1, 16 |
| `src/noteninja/errors.py` | `NoteNinjaError` and its subclasses | 2 |
| `src/noteninja/config.py`, `.env.example` | `Settings` | 2 |
| `src/noteninja/domain.py` | Core immutable types (§3) | 3 |
| `src/noteninja/text.py` | Normalisation with offset mapping, word and token estimates | 4 |
| `src/noteninja/sources/` (`__init__`, `cleanup`, `captions`, `transcript`) | Lecture readers | 5 |
| `src/noteninja/notes/` (`__init__`, `markdown`) | Note readers | 6 |
| `src/noteninja/pipeline/windowing.py` | Windows (§4.2) | 7 |
| `src/noteninja/pipeline/verify.py` | Quote location, duplicate removal, verdict checks (§4.4, §4.6) | 8, 14 |
| `src/noteninja/llm/` (`client`, `schemas`, `fake`, `ollama_client`) | Model client interface and adapters (§5) | 9, 10 |
| `src/noteninja/cache.py` | Content-hash cache (§6) | 11 |
| `src/noteninja/prompts/` (`__init__`, `extract.v1.md`, `compare.v1.md`) | Versioned prompts | 12, 13 |
| `src/noteninja/pipeline/extract.py`, `compare.py`, `rank.py`, `review.py` | Pipeline steps and orchestration | 12–15 |
| `src/noteninja/report/` (`markdown`, `json`) | Report rendering | 15 |
| `src/noteninja/cli.py` | Typer app (§8) | 16 |
| `examples/tcp-congestion/` | Sample lecture, notes, generated review | 17 |
| `evals/` | Dataset loader, scoring, benchmark, report, long-lecture builder | 18, 19 |
| `.github/workflows/ci.yml`, `.github/dependabot.yml` | CI and updates | 20 |

---

### Task 1: Project skeleton and tooling

**Files:**
- Create: `pyproject.toml`, `.python-version`, `.gitattributes`, `.pre-commit-config.yaml`, `src/noteninja/__init__.py`, `src/noteninja/__main__.py`, `src/noteninja/py.typed`, `tests/test_package.py`
- Modify: `.gitignore` (append `*.review.md`, `*.review.json`)

**Interfaces:**
- Produces:
  - `noteninja.__version__: str = "0.1.0"`;
  - the console script `noteninja = "noteninja.cli:app"` (Task 16 adds the module).

- [ ] **Step 1: Write the failing test** `tests/test_package.py`

```python
import noteninja

def test_version() -> None:
    assert noteninja.__version__ == "0.1.0"
```

- [ ] **Step 2: Run it.** `uv run pytest` fails because there's no project yet.

- [ ] **Step 3: Create the project files.** `pyproject.toml` contains:

```toml
[project]
name = "noteninja"
version = "0.1.0"
description = "Reviews your own lecture notes against the lecture, locally, with open models."
readme = "README.md"
license = "MIT"
license-files = ["LICENSE"]
authors = [{ name = "Lingesh S" }]
requires-python = ">=3.14"
dependencies = [
  "httpx>=0.28.1",
  "ollama>=0.6.3",
  "pydantic>=2.14.2",
  "pydantic-settings>=2.16.2",
  "rapidfuzz>=3.14.6",
  "rich>=15.0.0",
  "typer>=0.27.3",
  "webvtt-py>=0.6.0",
]

[project.scripts]
noteninja = "noteninja.cli:app"

[dependency-groups]
dev = [
  "hypothesis>=6.170.14",
  "mypy>=2.4.1",
  "pre-commit>=4.7.0",
  "pytest>=9.2.0",
  "pytest-cov>=7.1.0",
  "ruff>=0.17.3",
]

[build-system]
requires = ["uv_build>=0.13.6,<0.14"]
build-backend = "uv_build"

[tool.ruff]
line-length = 100
target-version = "py314"

[tool.ruff.lint]
select = ["E", "F", "W", "I", "UP", "B", "SIM", "RUF", "N", "PT"]

[tool.mypy]
python_version = "3.14"
strict = true
plugins = ["pydantic.mypy"]
files = ["src", "tests"]

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-m 'not ollama' --cov --cov-report=term-missing"
markers = ["ollama: needs a running Ollama server with the configured model"]

[tool.coverage.run]
source = ["noteninja"]
branch = true

[tool.coverage.report]
fail_under = 85
show_missing = true
```

The other files:
- **`.gitattributes`:** `* text=auto eol=lf`.
- **`.pre-commit-config.yaml`:**
  - `astral-sh/ruff-pre-commit` at rev `v0.17.3`, with hooks `ruff-check` (args `[--fix]`) and `ruff-format`;
  - `pre-commit/pre-commit-hooks` at rev `v6.0.0`, with `end-of-file-fixer`, `trailing-whitespace`, `check-yaml`, `check-toml` and `check-added-large-files`.
- **`__main__.py`:** a placeholder for now; Task 16 wires it to the app.
- **webvtt-py typing:** if it has no type information, add a mypy override `module = ["webvtt.*"]` with `ignore_missing_imports = true`.

- [ ] **Step 4: Run the gates.** Run `uv sync`, which creates `uv.lock`. Then `uv run pytest`, `uv run ruff check`, `uv run ruff format --check` and `uv run mypy` should all pass, and `uv run pre-commit run --all-files` should pass too.

- [ ] **Step 5: Commit.** Run `git add --renormalize .`, then commit everything as `set up python project`.

---

### Task 2: Settings and errors

**Files:**
- Create: `src/noteninja/errors.py`, `src/noteninja/config.py`, `.env.example`, `tests/test_config.py`

**Interfaces:**
- Produces:
  - **Errors:** `NoteNinjaError(Exception)`; `InputError(NoteNinjaError)`; `NotesTooLongError(InputError)`; `ModelUnavailableError(NoteNinjaError)`; `ModelOutputError(NoteNinjaError)`.
  - **Settings:** `Settings(BaseSettings)` with `env_prefix="NOTENINJA_"`, `env_file=".env"` and `extra="ignore"`. Fields and defaults:

| Field | Type | Default | Rule |
|---|---|---|---|
| `model` | `str` | `"qwen3.5:4b"` | |
| `ollama_host` | `str` | `"http://localhost:11434"` | |
| `context_tokens` | `int` | `16384` | ≥ 2048 |
| `seed` | `int` | `7` | |
| `timeout_seconds` | `float` | `300` | > 0 |
| `window_seconds` | `float` | `240` | > 0 |
| `overlap_seconds` | `float` | `30` | ≥ 0 and < `window_seconds` |
| `quote_match_threshold` | `int` | `90` | 50 to 100 |
| `max_findings` | `int` | `15` | ≥ 1 |
| `cache_dir` | `Path` | `~/.cache/noteninja` | `~` expanded |

- [ ] **Step 1: Write the failing tests** `tests/test_config.py`

```python
def test_defaults(clean_env: None) -> None:            # fixture: chdir to tmp_path, delete NOTENINJA_* vars
    s = Settings()
    assert (s.model, s.ollama_host) == ("qwen3.5:4b", "http://localhost:11434")
    assert (s.context_tokens, s.seed, s.timeout_seconds) == (16384, 7, 300)
    assert (s.window_seconds, s.overlap_seconds, s.quote_match_threshold, s.max_findings) == (240, 30, 90, 15)
    assert s.cache_dir == Path.home() / ".cache" / "noteninja"

def test_env_override(clean_env: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NOTENINJA_MODEL", "phi4-mini"); monkeypatch.setenv("NOTENINJA_SEED", "3")
    assert (Settings().model, Settings().seed) == ("phi4-mini", 3)

def test_overlap_must_be_shorter_than_window() -> None:
    with pytest.raises(ValidationError):
        Settings(window_seconds=60, overlap_seconds=60)

def test_threshold_bounds() -> None:
    with pytest.raises(ValidationError):
        Settings(quote_match_threshold=101)

def test_cache_dir_expands_user() -> None:
    assert Settings(cache_dir=Path("~/x")).cache_dir == Path.home() / "x"

def test_env_example_lists_every_setting() -> None:
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    for name in Settings.model_fields:
        assert f"NOTENINJA_{name.upper()}=" in text
```

- [ ] **Step 2: Run them.** `uv run pytest tests/test_config.py -v` fails with an import error.
- [ ] **Step 3: Implement** `errors.py`, `Settings` in `config.py` (a model validator enforces the overlap rule), and `.env.example`. Each setting is commented out at its default with a one-line explanation.
- [ ] **Step 4: Run them again.** All pass, and the gates pass.
- [ ] **Step 5: Commit** as `add settings and errors`.

---

### Task 3: Domain types

**Files:**
- Create: `src/noteninja/domain.py`, `tests/test_domain.py`

**Interfaces:**
- Produces (all frozen Pydantic models; `Importance`, `Label` and `Placement` are `Literal` aliases):

```python
Importance = Literal["high", "medium", "low"]
Label = Literal["covered", "partial", "missed", "conflict"]
Placement = Literal["main", "worth_a_check", "lower_priority", "covered", "unchecked", "dropped"]

class Segment:      index: int; start: float; end: float; text: str
class Transcript:   source: str; segments: tuple[Segment, ...]; sha256: str
class Window:       id: int; start: float; end: float; first_segment: int; last_segment: int
                    text: str; segment_offsets: tuple[int, ...]   # start of each segment's text in `text`
class NoteLine:     number: int; text: str; heading_path: tuple[str, ...]
class Notes:        source: str; lines: tuple[NoteLine, ...]; sha256: str
class ModelInfo:    name: str; digest: str; context_tokens: int
class TeachingPoint: id: str; window_id: int; summary: str; quote: str; key_terms: tuple[str, ...]
                    importance: Importance; start: float; end: float; quote_score: float
class Verdict:      point_id: str; label: Label; note_lines: tuple[int, ...]; notes_quote: str | None
                    explanation: str; suggested_fix: str | None; fix_anchor_line: int | None
class CheckResult:  name: str; passed: bool; detail: str = ""
class Finding:      point: TeachingPoint; verdict: Verdict | None; placement: Placement; score: int
                    checks: tuple[CheckResult, ...]
class ReviewStats:  points_extracted: int; points_kept: int; duplicates_removed: int
                    dropped: dict[str, int]; labels: dict[str, int]; unjudged: tuple[str, ...]
                    failed_windows: tuple[int, ...]; failed_batches: tuple[int, ...]
class ReviewMeta:   noteninja_version: str; created_at: datetime; lecture: str; notes: str
                    lecture_sha256: str; notes_sha256: str; model: ModelInfo
                    prompts: dict[str, str]; settings: dict[str, object]; timings: dict[str, float]
class Review:       schema_version: Literal[1] = 1; meta: ReviewMeta; findings: tuple[Finding, ...]; stats: ReviewStats
```

- [ ] **Step 1: Write the failing tests:**
  - `test_segment_rejects_end_before_start`;
  - `test_transcript_requires_segments_sorted_and_indexed` (a `segments[i].index == i` violation and an unsorted list both raise);
  - `test_transcript_rejects_empty`;
  - `test_notes_line_numbers_are_consecutive_from_one`;
  - `test_models_are_frozen` (assigning `Segment(...).text` raises `ValidationError`);
  - `test_review_json_round_trip`: `Review.model_validate_json(r.model_dump_json()) == r` for a small hand-built review.
- [ ] **Step 2: Run them.** They fail.
- [ ] **Step 3: Implement** `domain.py` with validators for the rules above. A segment must have `0 <= start <= end` and non-blank text. `meta.lecture` and `meta.notes` hold file names, not full paths.
- [ ] **Step 4: Run them again.** They pass.
- [ ] **Step 5: Commit** as `add domain types`.

---

### Task 4: Text normalisation

**Files:**
- Create: `src/noteninja/text.py`, `tests/test_text.py`

**Interfaces:**
- Produces:
  - `NormalizedText` (frozen dataclass) with `text: str`, `offsets: tuple[int, ...]` and `to_original(start: int, end: int) -> tuple[int, int]`;
  - `normalize(text: str) -> NormalizedText`;
  - `word_count(text: str) -> int`;
  - `estimate_tokens(text: str) -> int`, which is `ceil(len(text) / 4)`.

**Rules,** applied per character so every output character maps to one input index:
1. Apply NFKC, then `casefold()`.
2. Map `‘ ’` to `'`, `“ ”` to `"`, and `– — −` to `-`.
3. Collapse whitespace runs to one space, and trim both ends.

`to_original(s, e)` returns `(offsets[s], offsets[e - 1] + 1)`.

- [ ] **Step 1: Write the failing tests**

```python
def test_normalize_basic() -> None:
    assert normalize("  The “Slow  Start”\n— phase ").text == 'the "slow start" - phase'

def test_to_original_maps_back() -> None:
    original = "A  “B”"
    n = normalize(original)                       # 'a "b"'
    s, e = n.to_original(2, 5)
    assert original[s:e] == "“B”"

def test_word_count_and_tokens() -> None:
    assert word_count("cwnd drops  to one") == 4
    assert estimate_tokens("abcd" * 10) == 10

@given(st.text())
def test_idempotent(s: str) -> None:
    assert normalize(normalize(s).text).text == normalize(s).text

@given(st.text())
def test_offsets_monotonic_and_in_bounds(s: str) -> None:
    n = normalize(s)
    assert list(n.offsets) == sorted(n.offsets) and all(0 <= o < len(s) for o in n.offsets)
```

- [ ] **Step 2: Run them.** They fail.
- [ ] **Step 3: Implement** `text.py`.
- [ ] **Step 4: Run them again.** They pass.
- [ ] **Step 5: Commit** as `add text normalisation`.

---

### Task 5: Lecture readers

**Files:**
- Create:
  - `src/noteninja/sources/__init__.py`, `cleanup.py`, `captions.py`, `transcript.py`
  - `tests/test_sources.py`
  - fixtures `tests/fixtures/lectures/basic.vtt`, `basic.srt` (same cues), `basic.txt`, `rollup.vtt`, `long_cue.vtt`, `overlap.vtt`, `empty.vtt`

**Interfaces:**
- Consumes: `Segment` and `Transcript` (Task 3), `normalize` and `word_count` (Task 4), `InputError` (Task 2).
- Produces:
  - `read_lecture(path: Path) -> Transcript`, which dispatches on `.vtt`, `.srt` or `.txt` (case-insensitive);
  - `SUPPORTED_LECTURE_SUFFIXES = (".vtt", ".srt", ".txt")`;
  - `parse_timestamp(value: str) -> float`, which accepts `HH:MM:SS.mmm`, `MM:SS.mmm` and SRT's `HH:MM:SS,mmm`;
  - `clean_segments(raw: Sequence[tuple[float, float, str]]) -> tuple[Segment, ...]`;
  - `MAX_SEGMENT_SECONDS = 60.0`, `MAX_SEGMENT_WORDS = 120`, `SPLIT_CHUNK_WORDS = 40`.

**Notes:**
- Captions are read with `webvtt.read` or `webvtt.from_srt`. Use `caption.text`, which strips cue tags including `<v ...>`. Parse `caption.start` and `caption.end` with `parse_timestamp`. **Don't** use `start_in_seconds`; it's a whole-second integer.
- `.txt` lines must look like `[mm:ss] text` or `[hh:mm:ss] text`. Lines without a timestamp continue the previous line.
  - Each line's end is the next line's start.
  - The last line ends at `start + max(2.0, words / 2.5)`.
  - A file with no timestamped lines raises `InputError`.
- Files are decoded as `utf-8-sig`. A `UnicodeDecodeError` becomes `InputError(f"{name} is not UTF-8 text. Save it as UTF-8 and try again.")`.
- `sha256` is computed over the file's bytes.

`clean_segments` runs these steps in order:

1. Collapse whitespace and drop empty cues.
2. **Roll-up removal:** let `k` be the longest word overlap, at least 2 words, between the end of the previous raw cue's text and the start of this cue. Remove those `k` words from this cue. If nothing is left, extend the previous segment's end and skip the cue.
3. **Overlap clipping:** if `start < previous.end`, set `previous.end = start`.
4. **Long-segment splitting:** a segment longer than `MAX_SEGMENT_SECONDS` or `MAX_SEGMENT_WORDS` is split into chunks of at most `SPLIT_CHUNK_WORDS` words, with times interpolated by word position.
5. Renumber `index` from 0.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.parametrize(("value", "seconds"),
    [("00:01:02.500", 62.5), ("01:02.250", 62.25), ("00:00:03,400", 3.4)])
def test_parse_timestamp(value: str, seconds: float) -> None:
    assert parse_timestamp(value) == pytest.approx(seconds)

def test_read_vtt() -> None:
    t = read_lecture(FIX / "basic.vtt")
    assert len(t.segments) == 4
    assert (t.segments[0].start, t.segments[0].end) == (0.0, 4.5)
    assert all("<" not in s.text for s in t.segments)            # voice tags stripped
    assert t.sha256 == hashlib.sha256((FIX / "basic.vtt").read_bytes()).hexdigest()

def test_read_srt_matches_vtt() -> None:
    assert [s.text for s in read_lecture(FIX / "basic.srt").segments] == \
           [s.text for s in read_lecture(FIX / "basic.vtt").segments]

def test_read_timestamped_txt() -> None:          # basic.txt: "[00:05] Hello there" ... 3 lines
    t = read_lecture(FIX / "basic.txt")
    assert t.segments[0].start == 5.0 and t.segments[0].end == t.segments[1].start

def test_rollup_captions_deduplicated() -> None:  # cues: "the window" / "the window\ngrows by one" / "grows by one\nevery round trip"
    text = " ".join(s.text for s in read_lecture(FIX / "rollup.vtt").segments)
    assert text == "the window grows by one every round trip"

def test_long_cue_is_split() -> None:             # one 90-second cue of 150 words
    segs = read_lecture(FIX / "long_cue.vtt").segments
    assert all(word_count(s.text) <= 40 for s in segs)
    assert segs[0].start == 10.0 and segs[-1].end == 100.0
    assert all(a.start < b.start for a, b in itertools.pairwise(segs))

def test_overlapping_cues_clipped() -> None:
    a, b = read_lecture(FIX / "overlap.vtt").segments[:2]
    assert a.end == b.start

def test_unsupported_extension(tmp_path: Path) -> None:
    (tmp_path / "x.pdf").write_bytes(b"%PDF")
    with pytest.raises(InputError, match=r"\.vtt, \.srt, \.txt"):
        read_lecture(tmp_path / "x.pdf")

def test_empty_file() -> None:
    with pytest.raises(InputError, match="no usable text"):
        read_lecture(FIX / "empty.vtt")

def test_non_utf8_transcript(tmp_path: Path) -> None:
    (tmp_path / "t.txt").write_bytes(b"[00:01] caf\xe9")
    with pytest.raises(InputError, match="UTF-8"):
        read_lecture(tmp_path / "t.txt")
```

- [ ] **Step 2: Run them.** They fail.
- [ ] **Step 3: Implement** the four modules and the fixtures.
- [ ] **Step 4: Run them again.** They pass.
- [ ] **Step 5: Commit** as `add lecture readers`.

---

### Task 6: Note readers

**Files:**
- Create: `src/noteninja/notes/__init__.py`, `markdown.py`, `tests/test_notes.py`, fixture `tests/fixtures/notes/basic.md`

**Interfaces:**
- Consumes: `NoteLine` and `Notes` (Task 3), `InputError` (Task 2).
- Produces:
  - `read_notes(path: Path) -> Notes`, for `.md`, `.markdown` or `.txt`;
  - `parse_note_lines(text: str, *, markdown: bool) -> tuple[NoteLine, ...]`.

**Rules:**
- Decode as `utf-8-sig` and split with `str.splitlines()`. Every line is kept, including blank ones, so `number` matches the file.
- An ATX heading (`^#{1,6}\s+`) outside fenced code blocks (``` or ~~~) updates a level stack. A heading line's `heading_path` includes itself.
- `.txt` files never produce headings.
- A file with no non-blank lines raises `InputError(f"{name} is empty.")`.
- Decode errors raise the same UTF-8 message as Task 5.

- [ ] **Step 1: Write the failing tests:**
  - `test_heading_paths`: in `basic.md`, the lines under `## Flow control` inside `# TCP` have `("TCP", "Flow control")`.
  - `test_line_numbers_include_blank_lines`: numbers run `1..N`, and blank lines have `text == ""`.
  - `test_bom_and_crlf`: write `b"\xef\xbb\xbf# A\r\nline\r\n"`. Expect two lines, `"# A"` and `"line"`, and `lines[1].heading_path == ("A",)`.
  - `test_code_block_hash_not_heading`.
  - `test_txt_has_no_headings`.
  - `test_empty_notes`: a whitespace-only file raises `InputError` matching `"empty"`.
  - `test_non_utf8_notes`: `b"caf\xe9"` raises `InputError` matching `"UTF-8"`.
  - `test_unsupported_notes`: `.docx` raises `InputError` matching `r"\.md, \.markdown, \.txt"`.
- [ ] **Step 2: Run them.** They fail.
- [ ] **Step 3: Implement** the module.
- [ ] **Step 4: Run them again.** They pass.
- [ ] **Step 5: Commit** as `add note readers`.

---

### Task 7: Windowing

**Files:**
- Create: `src/noteninja/pipeline/__init__.py`, `windowing.py`, `tests/test_windowing.py`

**Interfaces:**
- Consumes: `Transcript` and `Window` (Task 3).
- Produces: `make_windows(transcript: Transcript, window_seconds: float, overlap_seconds: float) -> tuple[Window, ...]`.

**Algorithm.** A window's `text` is `" ".join(segment texts)`, and `segment_offsets` records where each segment starts in it.

```text
i = 0
while i < n:
    j = i
    while j + 1 < n and segs[j+1].end - segs[i].start <= window_seconds: j += 1
    emit window(i..j)
    if j == n - 1: break
    i = max(i + 1, first k in (i+1 .. j+1) with segs[k].start >= segs[j].end - overlap_seconds)
if len(windows) > 1 and windows[-1] duration < window_seconds / 3: merge it into windows[-2]
```

- [ ] **Step 1: Write the failing tests**

```python
def test_regular_windows() -> None:          # 20 segments of 30 s covering 0-600 s
    w = make_windows(transcript_of(durations=[30] * 20), 240, 30)
    assert [(x.start, x.end) for x in w] == [(0, 240), (210, 450), (420, 600)]
    assert [x.id for x in w] == [0, 1, 2]

def test_short_last_window_is_merged() -> None:   # 9 segments of 30 s covering 0-270 s
    assert [(x.start, x.end) for x in make_windows(transcript_of(durations=[30] * 9), 240, 30)] == [(0, 270)]

def test_single_segment() -> None:
    assert len(make_windows(transcript_of(durations=[12]), 240, 30)) == 1

def test_text_and_offsets() -> None:
    w = make_windows(transcript_of(texts=["a b", "c"], durations=[5, 5]), 240, 30)[0]
    assert w.text == "a b c" and w.segment_offsets == (0, 4)

@given(st.lists(st.floats(1, 60), min_size=1, max_size=200))
def test_every_segment_covered(durations: list[float]) -> None:
    w = make_windows(transcript_of(durations=durations), 240, 30)
    covered = {i for x in w for i in range(x.first_segment, x.last_segment + 1)}
    assert covered == set(range(len(durations)))
    assert [x.start for x in w] == sorted(x.start for x in w)
```

`transcript_of` is a test helper in `tests/helpers.py`, which later tasks reuse.

- [ ] **Step 2: Run them.** They fail.
- [ ] **Step 3: Implement** `make_windows`.
- [ ] **Step 4: Run them again.** They pass.
- [ ] **Step 5: Commit** as `add windowing`.

---

### Task 8: Quote location and duplicate removal

**Files:**
- Create: `src/noteninja/pipeline/verify.py`, `tests/test_verify_quotes.py`

**Interfaces:**
- Consumes: `normalize` and `word_count` (Task 4), `Window`, `Transcript` and `TeachingPoint` (Task 3).
- Produces:
  - `QuoteMatch` (frozen dataclass) with `score: float`, `start: float` and `end: float`;
  - `MIN_QUOTE_WORDS = 4`;
  - `locate_quote(quote: str, window: Window, transcript: Transcript, threshold: int) -> QuoteMatch | None`;
  - `dedupe_points(points: Sequence[TeachingPoint], overlap_seconds: float) -> tuple[tuple[TeachingPoint, ...], int]`, which returns the kept points sorted by `start` and the number removed.

**Algorithm for `locate_quote`:**

```text
if word_count(quote) < MIN_QUOTE_WORDS: return None
nq, nw = normalize(quote), normalize(window.text)
pos = nw.text.find(nq.text)
if pos >= 0: span, score = (pos, pos + len(nq.text)), 100.0
else:
    al = rapidfuzz.fuzz.partial_ratio_alignment(nq.text, nw.text, score_cutoff=threshold)
    if al is None: return None
    span, score = (al.dest_start, al.dest_end), al.score
s, e = nw.to_original(*span)
first, last = segment index containing s, and containing e - 1   # bisect over window.segment_offsets
return QuoteMatch(score, transcript.segments[window.first_segment + first].start,
                         transcript.segments[window.first_segment + last].end)
```

**Duplicate rule:** two points are duplicates when their time ranges overlap by more than half of the shorter one. They're also duplicates when `fuzz.token_set_ratio(a.summary, b.summary) >= 85` and `abs(a.start - b.start) <= overlap_seconds`. Keep higher importance, then the longer quote, then the earlier point.

- [ ] **Step 1: Write the failing tests:**
  - `test_exact_quote`: a verbatim quote from segment 2 gives `score == 100.0` and segment 2's times.
  - `test_quote_spanning_two_segments`: the start of the first segment and the end of the second.
  - `test_fuzzy_quote`: `"and we go in to slow start again"` against `"and we go into slow start again"` gives `score >= 90` and the right segment.
  - `test_paraphrase_not_found`: `"the congestion window gets reset to its minimum"` gives `None`.
  - `test_quote_from_notes_not_found`: a line that only exists in the notes gives `None`.
  - `test_short_quote_rejected`: a 3-word quote gives `None`.
  - **Property** `test_any_exact_run_is_located`: build a transcript from unique words `w0 w1 ...`. Any run of 4 or more consecutive words is located with score 100, and `start`/`end` match the segments that hold its first and last words.
  - `test_dedupe_overlapping_points`: 80% time overlap keeps one point, the higher-importance one.
  - `test_dedupe_similar_summaries_close_in_time`.
  - `test_distinct_points_kept`: the result is sorted by `start`, and the removed count is right.
- [ ] **Step 2: Run them.** They fail.
- [ ] **Step 3: Implement** the functions.
- [ ] **Step 4: Run them again.** They pass.
- [ ] **Step 5: Commit** as `add quote location and duplicate removal`.

---

### Task 9: Model client interface, schemas and fake

**Files:**
- Create: `src/noteninja/llm/__init__.py`, `client.py`, `schemas.py`, `fake.py`, `tests/test_llm_fake.py`

**Interfaces:**
- Consumes: `ModelInfo`, `Importance` and `Label` (Task 3), `ModelOutputError` (Task 2).
- Produces:

```python
# client.py
T = TypeVar("T", bound=BaseModel)
class GenerationRequest(BaseModel, frozen=True): system: str; prompt: str; think: bool = False
@dataclass(frozen=True)
class Generation(Generic[T]): value: T; prompt_tokens: int; output_tokens: int; duration_s: float
class LLMClient(Protocol):
    def generate(self, request: GenerationRequest, schema: type[T]) -> Generation[T]: ...
    def describe(self) -> ModelInfo: ...

# schemas.py (what the model returns; no timestamps)
class ExtractedPoint(BaseModel): summary: str (<= 300 chars); quote: str (<= 400 chars)
                                 key_terms: list[str] (1 to 5 items); importance: Importance
class ExtractionResult(BaseModel): points: list[ExtractedPoint] (<= 40 items)
class ModelVerdict(BaseModel): point_id: str; label: Label; note_lines: list[int]
                               notes_quote: str | None; explanation: str (<= 300 chars)
                               suggested_fix: str | None; fix_anchor_line: int | None
class ComparisonResult(BaseModel): verdicts: list[ModelVerdict]

# fake.py
Responder = Callable[[GenerationRequest, type[BaseModel]], BaseModel | Exception]
class FakeLLMClient:
    def __init__(self, responder: Responder, info: ModelInfo | None = None) -> None
    requests: list[GenerationRequest]
    # info defaults to ModelInfo(name="fake", digest="fake-digest", context_tokens=16384)
```

- [ ] **Step 1: Write the failing tests:**
  - `test_fake_returns_generation`: the value has the schema type, and `prompt_tokens == output_tokens == 0`.
  - `test_fake_raises_returned_exception`.
  - `test_fake_rejects_wrong_type` (raises `TypeError`).
  - `test_fake_records_requests`.
  - `test_schemas_have_no_timestamps`: `"start"` and `"end"` are not in `json.dumps(ExtractionResult.model_json_schema())`.
  - `test_key_terms_bounds`: zero terms and six terms both raise `ValidationError`.
  - `test_fake_satisfies_protocol`: `client: LLMClient = FakeLLMClient(...)` type-checks under mypy.
- [ ] **Step 2: Run them.** They fail.
- [ ] **Step 3: Implement** the three modules.
- [ ] **Step 4: Run them again.** They pass.
- [ ] **Step 5: Commit** as `add model client interface and fake`.

---

### Task 10: Ollama adapter

**Files:**
- Create: `src/noteninja/llm/ollama_client.py`, `tests/test_ollama_client.py`

**Interfaces:**
- Consumes: `Settings` (Task 2), `LLMClient`, `GenerationRequest` and `Generation` (Task 9), `ModelInfo` (Task 3), errors (Task 2).
- Produces:
  - `OllamaClient(settings: Settings, *, transport: httpx.BaseTransport | None = None, sleep: Callable[[float], None] = time.sleep)`, which implements `LLMClient`;
  - `BACKOFF_SECONDS = (1.0, 4.0)`.

**Behaviour.** The adapter builds `ollama.Client(host=settings.ollama_host, timeout=settings.timeout_seconds, transport=transport)`. The client passes extra options to `httpx.Client`.

- **`describe()`:**
  - Call `client.list()` and find the entry whose `.model` equals `settings.model` (or `settings.model + ":latest"`). Return `ModelInfo(name, digest, settings.context_tokens)`.
  - Model not found: `ModelUnavailableError(f"Model {m} is not pulled. Run: ollama pull {m}")`.
  - Built-in `ConnectionError`: `ModelUnavailableError(f"Can't reach Ollama at {host}. Start it with: ollama serve")`.
- **Thinking support:** on the first `generate`, call `client.show(model)`. Thinking is supported when `"thinking" in (resp.capabilities or [])`. Pass `think=request.think` only when it's supported; otherwise leave `think` out of the call.
- **`generate()`:**
  - Call `client.chat(model=..., messages=[{"role": "system", ...}, {"role": "user", ...}], format=schema.model_json_schema(), options={"temperature": 0, "seed": settings.seed, "num_ctx": settings.context_tokens}, think=...)`.
  - Parse the reply with `schema.model_validate_json(resp.message.content)`.
  - Tokens come from `prompt_eval_count` and `eval_count` (`None` means 0). Duration is `total_duration / 1e9`.
- **Retries:**
  - `ConnectionError` or `httpx.TimeoutException`: retry after `sleep(1.0)` and then `sleep(4.0)`. After that, raise `ModelUnavailableError`.
  - `ollama.ResponseError` with `status_code == 404`: raise `ModelUnavailableError` with the pull hint.
  - Any other `ResponseError`: raise `ModelUnavailableError(f"Ollama error {code}: {error}")`.
  - Invalid output: retry once, with `"\n\nYour last reply did not match the schema: {first error}. Reply again with JSON only."` appended to the prompt. If it's still invalid, raise `ModelOutputError`.

- [ ] **Step 1: Write the failing tests** with `httpx.MockTransport`, a handler that routes `/api/tags`, `/api/show` and `/api/chat`:
  - `test_generate_sends_schema_and_options`: the request JSON has `model`, `format == ExtractionResult.model_json_schema()`, `options == {"temperature": 0, "seed": 7, "num_ctx": 16384}` and `think is False`, for a model whose capabilities include `"thinking"`.
  - `test_think_omitted_without_thinking_capability`: with capabilities `["completion"]`, `"think"` isn't in the request.
  - `test_token_counts_and_duration`.
  - `test_invalid_output_retried_once`: the second attempt's prompt contains `"did not match the schema"`.
  - `test_invalid_output_twice_raises`: raises `ModelOutputError`.
  - `test_connection_error_retries_then_unavailable`: the transport raises `httpx.ConnectError`. Expect `ModelUnavailableError`, and the recorded sleeps equal `[1.0, 4.0]`.
  - `test_timeout_retries`: `httpx.ReadTimeout`.
  - `test_model_not_found_404`: the message contains `"ollama pull"`.
  - `test_describe_returns_digest`.
  - `test_describe_missing_model`: contains `"ollama pull qwen3.5:4b"`.
  - `test_describe_server_down`: contains `"ollama serve"`.
- [ ] **Step 2: Run them.** They fail.
- [ ] **Step 3: Implement** `OllamaClient`.
- [ ] **Step 4: Run them again.** They pass.
- [ ] **Step 5: Commit** as `add ollama client`.

---

### Task 11: Result cache

**Files:**
- Create: `src/noteninja/cache.py`, `tests/test_cache.py`

**Interfaces:**
- Produces:

```python
class Cache:
    def __init__(self, root: Path, *, enabled: bool = True) -> None
    @staticmethod
    def key(payload: Mapping[str, object]) -> str        # sha256 of json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    def get(self, stage: str, key: str) -> dict[str, Any] | None
    def put(self, stage: str, key: str, value: Mapping[str, Any]) -> None   # root/stage/key[:2]/key.json, atomic
    def clear(self) -> int                               # number of files removed
```

- [ ] **Step 1: Write the failing tests:**
  - `test_round_trip`.
  - `test_key_ignores_dict_order_and_changes_with_values`.
  - `test_layout`: the file is at `root/"extract"/key[:2]/f"{key}.json"`.
  - `test_corrupt_entry_ignored_then_overwritten`.
  - `test_disabled_cache_reads_and_writes_nothing`.
  - `test_clear_returns_count`.
  - `test_failed_write_leaves_no_files`: monkeypatch `os.replace` to raise. Expect the error to propagate, no `key.json` to exist, and no temporary file to be left behind.
- [ ] **Step 2: Run them.** They fail.
- [ ] **Step 3: Implement** the cache. Write to a temporary file in the same folder, then `os.replace` it; delete the temporary file on failure.
- [ ] **Step 4: Run them again.** They pass.
- [ ] **Step 5: Commit** as `add result cache`.

---

### Task 12: Prompts and the extraction step

**Files:**
- Create: `src/noteninja/prompts/__init__.py`, `extract.v1.md`, `src/noteninja/pipeline/extract.py`, `tests/test_prompts.py`, `tests/test_extract.py`

**Interfaces:**
- Consumes: `Window`, `Transcript` and `TeachingPoint` (Task 3), `locate_quote`, `dedupe_points` and `MIN_QUOTE_WORDS` (Task 8), `LLMClient`, `GenerationRequest` and `ExtractionResult` (Task 9), `Cache` (Task 11), `Settings` (Task 2).
- Produces:

```python
# prompts/__init__.py
class Prompt(BaseModel, frozen=True):
    name: str; version: str; system: str; user_template: str
    def render(self, **values: str) -> str          # string.Template(...).substitute; missing key raises KeyError
    @property
    def id(self) -> str                              # f"{name}.{version}"
def load_prompt(name: str, version: str = "v1") -> Prompt   # file f"{name}.{version}.md", split on the line "---user---"

# pipeline/extract.py
@dataclass(frozen=True)
class ExtractionOutcome:
    points: tuple[TeachingPoint, ...]; extracted: int; duplicates_removed: int
    dropped: dict[str, int]; failed_windows: tuple[int, ...]; prompt_tokens: int; output_tokens: int
def extract_points(transcript: Transcript, windows: Sequence[Window], client: LLMClient, cache: Cache,
                   settings: Settings, on_progress: Callable[[int, int], None] | None = None) -> ExtractionOutcome
```

**Prompt `extract.v1.md`.**
- **System part** gives these rules:
  - list every fact, definition, rule, step or warning the lecturer states;
  - copy a quote of 6 to 40 words exactly, character for character, from the text;
  - give 2 to 5 key terms;
  - importance `high` for definitions, formulas, rules and anything stressed or repeated, `medium` for supporting detail, `low` for asides;
  - no commentary.
- **User part:** `$window_text`.

**Behaviour:**
- **Cache payload:** `{"stage": "extract", "prompt": prompt.id, "model": info.name, "digest": info.digest, "seed": settings.seed, "num_ctx": settings.context_tokens, "think": False, "text": window.text}`.
- **Point ids:** `f"w{window.id}-p{n}"`.
- **Drop reasons:** `"quote_too_short"` (checked before `locate_quote`) and `"quote_not_found"`.
- **Errors:** `ModelOutputError` adds the window to `failed_windows`, and the run continues. `ModelUnavailableError` propagates.

- [ ] **Step 1: Write the failing tests** (prompt loader and extraction, using `FakeLLMClient`):
  - `test_load_extract_prompt`: non-empty `system`, and `id == "extract.v1"`.
  - `test_render_missing_value_raises`.
  - `test_unknown_prompt_raises` (`FileNotFoundError`).
  - `test_points_get_timestamps_from_quotes`.
  - `test_paraphrased_quote_dropped`: expect `dropped == {"quote_not_found": 1}` and no point.
  - `test_short_quote_dropped`: `{"quote_too_short": 1}`.
  - `test_requests_disable_thinking_and_omit_timestamps`: every request has `think is False`, and there's no `re.search(r"\d\d:\d\d", prompt)`.
  - `test_cached_run_makes_no_calls`: a second `extract_points` with the same cache leaves `fake.requests` empty.
  - `test_failed_window_recorded`: `failed_windows == (1,)`, and the other windows produce points.
  - `test_model_unavailable_propagates`.
  - `test_duplicates_across_windows_removed`.
- [ ] **Step 2: Run them.** They fail.
- [ ] **Step 3: Implement** the loader, the prompt file and `extract_points`.
- [ ] **Step 4: Run them again.** They pass.
- [ ] **Step 5: Commit** as `add extraction step`.

---

### Task 13: Comparison step

**Files:**
- Create: `src/noteninja/prompts/compare.v1.md`, `src/noteninja/pipeline/compare.py`, `tests/test_compare.py`

**Interfaces:**
- Consumes: Tasks 2, 3, 4 (`estimate_tokens`), 9, 11 and 12 (`load_prompt`).
- Produces:

```python
MAX_POINTS_PER_BATCH = 20
MAX_POINT_TOKENS_PER_BATCH = 4000
def render_notes(notes: Notes) -> str                 # "L{n}: {text}" per line, joined with "\n"
def render_points(points: Sequence[TeachingPoint]) -> str   # f'{p.id} | {p.summary} | "{p.quote}"' per line
def batch_points(points: Sequence[TeachingPoint]) -> tuple[tuple[TeachingPoint, ...], ...]
@dataclass(frozen=True)
class ComparisonOutcome:
    verdicts: dict[str, Verdict]; unjudged: tuple[str, ...]; failed_batches: tuple[int, ...]
    prompt_tokens: int; output_tokens: int
def compare_points(points: Sequence[TeachingPoint], notes: Notes, client: LLMClient, cache: Cache,
                   settings: Settings, on_progress: Callable[[int, int], None] | None = None) -> ComparisonOutcome
```

**Prompt `compare.v1.md`.**
- **System part:**
  - give exactly one verdict per point id;
  - the labels mean exactly what §4.6 and the concept say;
  - `note_lines` cite the lines relied on;
  - `notes_quote` is copied from those lines;
  - `suggested_fix` is one short line in the student's style;
  - `fix_anchor_line` is where it belongs;
  - extra material in the notes isn't an error.
- **User part:** `$notes` and `$points`.

**Behaviour:**
- **Notes budget:** if `estimate_tokens(render_notes(notes)) > settings.context_tokens // 2`, raise `NotesTooLongError(f"Your notes are about {n} tokens; the limit is {limit}. Split them by lecture and try again.")`.
- **Cache payload:** `{"stage": "compare", "prompt": prompt.id, "model", "digest", "seed", "num_ctx", "think": False, "notes_sha256": notes.sha256, "points": [[id, summary, quote], ...]}`.
- **Verdicts:**
  - Verdicts for unknown ids are ignored; the first verdict per id wins.
  - Points without a verdict, and every point of a failed batch, go into `unjudged`.

- [ ] **Step 1: Write the failing tests:**
  - `test_batches_by_count`: 45 points give batch sizes `(20, 20, 5)`.
  - `test_batches_by_token_budget`.
  - `test_render_notes_format`: `"L1: # TCP\nL2: \nL3: slow start doubles cwnd"`.
  - `test_notes_too_long`.
  - `test_verdicts_mapped_by_point_id`.
  - `test_unknown_ids_ignored`.
  - `test_missing_verdicts_are_unjudged`.
  - `test_failed_batch_marks_points_unjudged`.
  - `test_cached_comparison_makes_no_calls`.
- [ ] **Step 2: Run them.** They fail.
- [ ] **Step 3: Implement** the prompt and the module.
- [ ] **Step 4: Run them again.** They pass.
- [ ] **Step 5: Commit** as `add comparison step`.

---

### Task 14: Verdict checks and ranking

**Files:**
- Modify: `src/noteninja/pipeline/verify.py`
- Create: `src/noteninja/pipeline/rank.py`, `tests/test_verify_verdicts.py`, `tests/test_rank.py`

**Interfaces:**
- Consumes: Tasks 3, 4 and 8.
- Produces:

```python
# verify.py
MAX_FIX_CHARS = 200
def check_verdict(point: TeachingPoint, verdict: Verdict, notes: Notes, threshold: int) -> Finding
# check names, in order: "lines_exist", "evidence_present", "notes_quote_matches", "absence_check", "fix_sanity"
# placement: "dropped" (no evidence / quote mismatch), "worth_a_check" (absence check failed), else "main" (provisional)

# rank.py
SEVERITY = {"conflict": 3, "missed": 2, "partial": 1, "covered": 0}
IMPORTANCE_WEIGHT = {"high": 3, "medium": 2, "low": 1}
def score(label: Label, importance: Importance) -> int
def rank_findings(findings: Sequence[Finding], max_findings: int) -> tuple[Finding, ...]
```

**Rules:**
- **Checks:** as in the §4.6 table.
- **Absence check,** for `missed`: a key term is "present" when it matches as a whole word in the normalised notes. Terms of 4 or more characters also count when `fuzz.partial_ratio(term, line) >= 90` on any line. The check's `detail` lists the matching line numbers.
- **Ranking:**
  - `covered` becomes `"covered"`.
  - `"dropped"`, `"worth_a_check"` and `"unchecked"` are kept as they are.
  - The rest are sorted by `(-score, start)`. The top `max_findings` with `score >= 2` become `"main"`, and the others `"lower_priority"`.
  - Output order: main, worth_a_check, lower_priority, covered, unchecked, dropped.

- [ ] **Step 1: Write the failing tests:**
  - `test_invalid_line_numbers_removed`: `(2, 999)` becomes `(2,)`.
  - `test_covered_without_lines_dropped`.
  - `test_notes_quote_mismatch_dropped`.
  - `test_missed_with_present_key_term_goes_to_worth_a_check`: the term `"rwnd"` is on line 51, and `detail` contains `"51"`.
  - `test_missed_with_absent_terms_stays_main`.
  - `test_long_fix_removed_and_bad_anchor_cleared`.
  - `test_score_values`: `score("conflict", "high") == 9` and `score("partial", "low") == 1`.
  - `test_main_sorted_and_capped`.
  - `test_low_scores_go_to_lower_priority`.
  - `test_covered_and_kept_placements`.
  - `test_output_order`.
- [ ] **Step 2: Run them.** They fail.
- [ ] **Step 3: Implement** the checks and ranking. A `Finding` is frozen, so use `model_copy(update=...)` to change it.
- [ ] **Step 4: Run them again.** They pass.
- [ ] **Step 5: Commit** as `add verdict checks and ranking`.

---

### Task 15: Review pipeline and reports

**Files:**
- Create:
  - `src/noteninja/pipeline/review.py`
  - `src/noteninja/report/__init__.py`, `markdown.py`, `json.py`
  - `tests/test_review.py`, `tests/test_report.py`, `tests/golden/review.md`
  - fixtures `tests/fixtures/review/lecture.vtt`, `notes.md`

**Interfaces:**
- Consumes: everything from Tasks 2 to 14.
- Produces:

```python
ProgressCallback = Callable[[str, int, int], None]        # (stage, done, total)
def run_review(lecture_path: Path, notes_path: Path, client: LLMClient, cache: Cache, settings: Settings, *,
               clock: Callable[[], datetime] = lambda: datetime.now(UTC),
               timer: Callable[[], float] = time.perf_counter,
               on_progress: ProgressCallback | None = None) -> Review
def format_time(seconds: float) -> str                    # 1421 -> "23:41", 3723 -> "1:02:03"
def render_markdown(review: Review) -> str
def render_json(review: Review) -> str                    # review.model_dump_json(indent=2)
def load_review(text: str) -> Review
```

**Behaviour:**
- **Order:** `run_review` reads both inputs first, which is cheap and catches path typos, then calls `client.describe()` before any model work. The pipeline then runs: window, extract, compare, check, rank.
- **Unjudged points** become findings with `verdict=None` and `placement="unchecked"`.
- **All windows failed:** raise `ModelUnavailableError(f"Every model call failed. Last error: {err}")`.
- **Meta:**
  - `settings` is `settings.model_dump(mode="json", exclude={"cache_dir"})`;
  - `prompts` is `{"extract": "extract.v1", "compare": "compare.v1"}`;
  - `timings` per stage come from `timer`.

**Markdown layout** (pinned by the golden file):

```text
# NoteNinja review: {notes file name}

- Lecture: `{lecture}` · Notes: `{notes}`
- Model: `{model}` (digest `{digest[:12]}`) · Created: {created_at ISO 8601}

**{points_kept} teaching points:** {covered} covered, {partial} partial, {missed} missed, {conflict} conflict. {dropped total} findings dropped by checks.

## Main findings

### CONFLICT · high importance · 23:41-23:58

- Lecture: "{quote}"
- Your notes: line 42: "{line text}"            (missed: nothing in "{section}" (lines a-b), or "nothing found")
- Suggested: line 42: "{fix}"                    (missed: after line N: "{fix}"; omitted when there is no fix)
- Why: {explanation}

## Worth a check
## Lower priority
## Not checked                                   (unchecked points and failed time ranges)
<details><summary>Covered points ({n})</summary> ... </details>
```

For `missed`, the section is the `heading_path[-1]` of `fix_anchor_line`. Its line range is the run of lines that share that heading path. Empty sections are left out.

- [ ] **Step 1: Write the failing tests:**
  - `test_end_to_end_with_fake`: the fake plants one conflict, one missed, one covered, one paraphrase (dropped at extraction) and one unjudged point. Check the expected placements and `stats`.
  - `test_main_findings_pass_every_check` (a ROADMAP done criterion): `all(c.passed for f in main for c in f.checks)`.
  - `test_all_windows_failed_raises_unavailable`.
  - `test_inputs_checked_before_model`: a missing notes file raises `InputError` even when `describe` would raise.
  - `test_describe_called_before_model_work`: the fake's `describe` raises `ModelUnavailableError`, and no `generate` call is made.
  - `test_markdown_matches_golden`: fixed clock `2026-11-01T10:00:00Z` and a timer that steps by 1.0. Setting `UPDATE_GOLDEN=1` rewrites the file.
  - `test_json_round_trip`: `load_review(render_json(r)) == r` and `schema_version == 1`.
  - `test_format_time`.
- [ ] **Step 2: Run them.** They fail.
- [ ] **Step 3: Implement** the pipeline and the reports. Write the golden file once and read it carefully before committing.
- [ ] **Step 4: Run them again.** They pass, and coverage stays at least 85%.
- [ ] **Step 5: Commit** as `add review pipeline and reports`.

---

### Task 16: Command-line interface

**Files:**
- Create: `src/noteninja/cli.py`, `tests/test_cli.py`
- Modify: `src/noteninja/__main__.py`

**Interfaces:**
- Consumes: `run_review`, `render_markdown` and `render_json` (Task 15), `OllamaClient` (Task 10), `Cache` (Task 11), `Settings` (Task 2), errors.
- Produces:
  - the Typer `app` with commands `review`, `doctor`, `cache clear` and a `--version` option;
  - `make_client(settings: Settings) -> LLMClient`, which returns `OllamaClient(settings)`. Tests monkeypatch `noteninja.cli.make_client`.

**Behaviour (§8):**
- **`review LECTURE NOTES`:**
  - Options: `--out PATH`, `--json PATH`, `--model TEXT`, `--max-findings INT`, `--no-cache`.
  - By default it writes `./{notes stem}.review.md` and `./{notes stem}.review.json`.
  - It shows a Rich progress bar, then a summary line with the counts and both paths.
  - If any window or batch failed, it adds `Warning: {n} model calls failed; those parts are listed under "Not checked".` and still exits 0.
- **`doctor`:** prints the Python version, whether Ollama is reachable, and the model with its digest. It exits 0 when all is well and 2 otherwise, printing the fix.
- **`cache clear`:** prints `Removed {n} cached results.`
- **Exit codes:** `InputError` exits 1 with `Error: {message}` on stderr. `ModelUnavailableError` exits 2 the same way. There are no tracebacks.
- **Remote host notice:** when the `ollama_host` hostname isn't `localhost`, `127.0.0.1` or `::1`, print `Note: sending lecture and notes text to Ollama at {host}.`

- [ ] **Step 1: Write the failing tests** with Typer's `CliRunner` and a fake client:
  - `test_review_writes_default_files`: run in `tmp_path`, check both files exist, exit 0, and the summary contains `"teaching points"`.
  - `test_review_custom_paths`.
  - `test_review_missing_lecture`: exit 1, with the file name in the output.
  - `test_review_unsupported_notes`: exit 1.
  - `test_review_model_unavailable`: exit 2, with `"ollama pull"` in the output.
  - `test_review_warns_on_failed_calls`: exit 0, and the output contains `"model calls failed"`.
  - `test_review_overrides`: `--model`, `--max-findings` and `--no-cache` reach the settings.
  - `test_remote_host_notice`.
  - `test_doctor_ok` and `test_doctor_unavailable` (exit 2 and the fix).
  - `test_cache_clear`.
  - `test_version`.
  - `test_python_dash_m`: the subprocess `[sys.executable, "-m", "noteninja", "--version"]` prints `0.1.0`.
- [ ] **Step 2: Run them.** They fail.
- [ ] **Step 3: Implement** `cli.py`, and wire `__main__.py` to `app()`.
- [ ] **Step 4: Run them again.** They pass.
- [ ] **Step 5: Commit** as `add command-line interface`.

---

### Task 17: Example lecture and Ollama integration test

**Files:**
- Create:
  - `examples/tcp-congestion/lecture.vtt`, `notes.md`, `README.md`
  - `tests/integration/test_ollama_review.py`
  - later: the generated `examples/tcp-congestion/review.md` and `review.json`

**Content rules:**
- **`lecture.vtt`:**
  - original text, about 10 minutes (1,400 to 1,600 words), in cues of 4 to 8 seconds;
  - covers slow start, AIMD congestion avoidance, fast retransmit on 3 duplicate ACKs, timeout behaviour, and the receiver window.
- **`notes.md`** is realistic student notes with headings, with these planted:
  - **1 conflict:** `timeout -> cwnd halves`;
  - **2 omissions:** the receiver-window cap, and the 3-duplicate-ACK trigger;
  - **1 partial:** slow start without the "doubles every round trip" detail.
- **The example's `README.md`** lists what is planted, so readers can judge the output.

- [ ] **Step 1: Write the integration test,** marked `@pytest.mark.ollama`. It runs `run_review` with `OllamaClient(Settings())` on the example and asserts:
  - no failed windows;
  - at least one main finding;
  - every main finding passes every check.
- [ ] **Step 2: Run it.** `uv run pytest -m ollama -v` passes on the laptop. In CI, `-m 'not ollama'` skips it.
- [ ] **Step 3: Generate the sample output:** `uv run noteninja review examples/tcp-congestion/lecture.vtt examples/tcp-congestion/notes.md --out examples/tcp-congestion/review.md --json examples/tcp-congestion/review.json`. Then repeat the run with Wi-Fi turned off and confirm it still works.
- [ ] **Step 4: Commit** as `add tcp example and ollama integration test`.

---

### Task 18: Evaluation harness

**Files:**
- Create:
  - `evals/__init__.py`, `__main__.py`, `dataset.py`, `scoring.py`, `run.py`, `report.py`, `long_lecture.py`
  - `tests/evals/test_dataset.py`, `test_scoring.py`, `test_long_lecture.py`, `test_run.py`
  - the fixture `tests/fixtures/evals/mini/` (1 lecture, its reference notes and 1 variant)
- Modify: `pyproject.toml` (`[tool.mypy] files` adds `"evals"`)

**Interfaces:**
- Consumes: `run_review`, `Finding`, `normalize`, `read_lecture`, `make_client`, `Settings`, `Cache`.
- Produces:

```python
# dataset.py
LabelKind = Literal["missed", "conflict"]
@dataclass(frozen=True) class EvalLabel: kind: LabelKind; start: float; end: float; quote: str
@dataclass(frozen=True) class EvalCase: lecture_id: str; variant: str; lecture_path: Path; notes_path: Path
                                        labels: tuple[EvalLabel, ...]
def load_dataset(root: Path) -> tuple[EvalCase, ...]
# layout: <root>/<lecture-id>/lecture.vtt, reference.md (a case with no labels),
#         variants/<name>.md + variants/<name>.labels.toml ([[labels]] kind, start = "mm:ss", end = "mm:ss", quote)

# scoring.py
@dataclass class CaseScore: true_positives: dict[str, int]; false_positives: dict[str, int]
                            false_negatives: dict[str, int]; wrong_kind: int
def score_case(findings: Sequence[Finding], labels: Sequence[EvalLabel], *,
               tolerance_s: float = 15.0, quote_threshold: int = 80) -> CaseScore
@dataclass class Metrics: precision: dict[str, float | None]; recall: dict[str, float | None]; f1: dict[str, float | None]
def summarize(scores: Sequence[CaseScore]) -> Metrics

# run.py / report.py / long_lecture.py
def run_benchmark(dataset_root: Path, model: str, seeds: Sequence[int], out_dir: Path, *,
                  client_factory: Callable[[Settings], LLMClient] = make_client) -> Path   # results JSON path
def write_results_table(results_dir: Path, out_path: Path) -> None
def concatenate_vtt(paths: Sequence[Path], target_seconds: float = 3600.0) -> str
```

**Matching algorithm.** "Shown" means placement `main` or `lower_priority`.

```text
shown = shown findings labelled missed or conflict;  partials = shown findings labelled partial
matches(f, l) = (f.point.start - tol <= l.end and f.point.end + tol >= l.start)
                or fuzz.partial_ratio(normalize(f.point.quote).text, normalize(l.quote).text) >= quote_threshold
for l in labels sorted by start:
    same = [f in shown, unmatched, f.verdict.label == l.kind, matches(f, l)]
    if same: mark best (highest quote similarity, then nearest in time) matched; tp[l.kind] += 1
    else:
        fn[l.kind] += 1
        if any(matches(f, l) for f in shown + partials): wrong_kind += 1
fp[label] += 1 for every unmatched finding in shown
```

**Results file** `evals/results/{YYYY-MM-DD}-{model with ':' replaced by '-'}.json` holds:
- `model`, `digest`, `date` and `seeds`;
- per-case scores;
- the mean, min and max of each metric across seeds;
- `evidence_pass_rate` (raw findings that survived the checks);
- `seconds_per_lecture_minute`;
- token totals.

**Commands:**
- `python -m evals run --model M [--dataset evals/datasets/v0] [--seeds 1 2 3]`
- `python -m evals report`, which regenerates `evals/RESULTS.md`
- `python -m evals timing --model M`, which builds a lecture of 60 minutes or more with `concatenate_vtt` (using the matching reference notes in order), times one review, and records it

- [ ] **Step 1: Write the failing tests:**
  - `test_load_mini_dataset`: two cases, with label times parsed to seconds.
  - `test_true_positive_same_kind`.
  - `test_false_positive_unmatched`.
  - `test_false_negative_unmatched_label`.
  - `test_wrong_kind_counted`.
  - `test_worth_a_check_ignored`.
  - `test_tolerance_boundary`: a label at 100–110 s; a finding at 125–130 s matches, but one at 126–130 s doesn't (dissimilar quotes).
  - `test_quote_similarity_fallback`.
  - `test_summarize_precision_recall`: `precision is None` when there are no findings.
  - `test_concatenate_vtt`: the output parses with `read_lecture`, lasts at least `target_seconds`, and its times increase.
  - `test_run_benchmark_with_fake`: on the mini dataset, it writes JSON with the keys above.
- [ ] **Step 2: Run them.** They fail.
- [ ] **Step 3: Implement** the harness.
- [ ] **Step 4: Run them again.** They pass, and mypy covers `evals`.
- [ ] **Step 5: Commit** as `add eval harness`.

---

### Task 19: Eval dataset v0

**Files:**
- Create: `evals/datasets/v0/{b-tree-indexes,gradient-descent,cpu-scheduling}/` with `lecture.vtt`, `reference.md`, `variants/omissions.md`, `variants/omissions.labels.toml`, `variants/errors.md` and `variants/errors.labels.toml`
- Create: `tests/evals/test_dataset_v0.py`

**Content rules:**
- **Lectures:** original text, 10 to 12 minutes each (1,400 to 1,800 words), in cues of 4 to 8 seconds.
- **`reference.md`** covers every teaching point.
- **The `omissions` variant** removes 4 points, at least 2 of them high importance, giving 4 `missed` labels.
- **The `errors` variant** changes 3 facts, giving 3 `conflict` labels.
- **Labels:** each label's `quote` is copied exactly from the lecture, and its time range covers the cue or cues.

- [ ] **Step 1: Write the integrity tests:**
  - `test_all_cases_load`: 9 cases.
  - `test_label_quotes_found_in_range`: every label quote is located with `locate_quote` in a window spanning its range.
  - `test_variants_differ_from_reference`.
- [ ] **Step 2: Write the dataset,** then run the tests until they pass.
- [ ] **Step 3: Commit** as `add eval dataset v0`.

---

### Task 20: CI, Dependabot and docs

**Files:**
- Create: `.github/workflows/ci.yml`, `.github/dependabot.yml`
- Modify:
  - `README.md`: setup with uv and Ollama, usage, the CI badge, and the example's real output;
  - `docs/ARCHITECTURE.md`: add `errors.py` to §2. In §3, use the implemented field names (`Window.first_segment`, `last_segment` and `segment_offsets`; `Finding.score`; `ReviewStats.duplicates_removed`) and list the six placements;
  - `docs/ROADMAP.md`: Phase 1 becomes "In progress".

**`ci.yml`:**

```yaml
name: ci
on:
  push:
    branches: [main]
  pull_request:
permissions:
  contents: read
jobs:
  checks:
    name: ${{ matrix.os }} / Python ${{ matrix.python }}
    runs-on: ${{ matrix.os }}
    strategy:
      fail-fast: false
      matrix:
        os: [ubuntu-latest, windows-latest]
        python: ["3.14"]
        include:
          - os: ubuntu-latest
            python: "3.15"
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
      - uses: astral-sh/setup-uv@68559e99cc807c1eb7e9238fd43a15bba460eec2 # v10.3.3
        with:
          version: "0.13.6"
          python-version: ${{ matrix.python }}
          enable-cache: true
      - run: uv sync --locked
      - run: uv run ruff check
      - run: uv run ruff format --check
      - run: uv run mypy
      - run: uv run pytest
```

**`dependabot.yml`:** `version: 2`, with weekly updates for `package-ecosystem: github-actions` and `package-ecosystem: uv`, both at `directory: /`.

- [ ] **Step 1: Add the files.** Then run `uv run pre-commit run --all-files`; `check-yaml` passes.
- [ ] **Step 2: Update the README,** and check that every command in it works when copied into a fresh terminal.
- [ ] **Step 3: Commit** as `add ci workflow and dependabot`.

---

### Task 21: Benchmark, default model and phase wrap-up

Run this locally with Ollama and the GPU. Ask the owner before downloading the models.

- [ ] **Step 1: Pull the candidates:** `ollama pull ministral-3:3b`, `ollama pull phi4-mini`, `ollama pull granite4:3b`.
- [ ] **Step 2: Run the benchmark:** `uv run python -m evals run --model <m> --seeds 1 2 3` for `qwen3.5:4b`, `ministral-3:3b`, `phi4-mini` and `granite4:3b`. Then run `uv run python -m evals report`.
- [ ] **Step 3: Choose the default** with the §11 rule: precision of at least 0.85, then the highest omission recall, then speed. If the winner isn't `qwen3.5:4b`, update `Settings.model`, `.env.example`, the README and the docs.
- [ ] **Step 4: Time a long lecture:** `uv run python -m evals timing --model <default>`. Record the minutes per 60-minute lecture in `evals/RESULTS.md`.
- [ ] **Step 5: Regenerate the example review** with the default model.
- [ ] **Step 6: Clean-machine check:** clone the branch into a temporary folder, run `uv sync --locked`, then run the example review. It passes.
- [ ] **Step 7: Update the docs:**
  - README: the benchmark summary and real output.
  - ROADMAP: tick the Phase 1 criteria that were met, and note any gaps against the targets with next steps.
  - CONCEPT and ARCHITECTURE: update them if the default model or the targets changed.
- [ ] **Step 8: Run the gates and commit** as `add phase 1 benchmark results`.
- [ ] **Step 9: Push and open the PR.** Push `phase-1-mvp` and open the PR "Phase 1: MVP". CI must pass on all three jobs. Demo: the offline example run, the report and the benchmark table.
