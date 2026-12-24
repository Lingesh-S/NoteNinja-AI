# Phase 2 (audio, video, Word and PDF) implementation plan

> Work through the tasks in order. Each task ends with passing checks and one commit. Steps use checkboxes (`- [ ]`) for tracking.

**Goal:** `noteninja review lecture.mp3 notes.docx` works end to end on the laptop: the recording is transcribed locally, and Word or PDF notes keep their headings and lists.

**Architecture:** two additions in front of an unchanged pipeline. Word and PDF readers turn files into the same `NoteLine`s that Markdown produces, through one shared block type. A `Transcriber` interface, with a faster-whisper adapter and a fake, turns a recording into the same `Transcript` that captions produce. Transcription is an optional extra, is cached, and finishes before Ollama loads its model.

**Tech stack (checked on PyPI, 2026-12-25):**
- Core: python-docx 1.2.0 (MIT), pypdf 7.4.2 (BSD-3)
- `audio` extra: faster-whisper 1.2.1 (MIT), PyAV 18.1.1 (BSD-3); these bring CTranslate2 4.9.4 and onnxruntime 1.32.0
- `audio-gpu` extra: NVIDIA cuBLAS 12.9.2 for CUDA 12
- Test audio only: piper-tts 1.9.2, run with `uvx` and never a dependency, because it's GPL-3.0

**Spec:**
- [ROADMAP.md](../ROADMAP.md): Phase 2 scope and done criteria.
- [ARCHITECTURE.md](../ARCHITECTURE.md): section numbers below (§) refer to it.
- [CONCEPT.md](../CONCEPT.md): what and why.

## Two parts, two pull requests

| Part | Branch | Tasks | Result |
|---|---|---|---|
| A: documents | `phase-2-documents` | 1–4 | Review captions against `.docx` and `.pdf` notes. Small, no GPU, useful alone |
| B: audio | `phase-2-audio`, cut from `main` after part A merges | 5–11 | Review against a recording |

Each part stops for review. If GPU setup turns out to be hard, part A has already shipped.

## Findings that shaped this plan

1. **A plain install of faster-whisper is broken today.** Version 1.2.1 passes `av.open()` an argument that PyAV 19 removed, so every file fails to decode ([#1738](https://github.com/SYSTRAN/faster-whisper/issues/1738)). The fix has no release yet, so we pin `av<19`, and CI decodes a real file so that an update can't break this unnoticed.
2. **onnxruntime can send telemetry.** faster-whisper uses it to detect speech, and on Linux it was seen looking up a Microsoft telemetry host ([#1722](https://github.com/SYSTRAN/faster-whisper/issues/1722)). NoteNinja promises no telemetry, so we switch it off before the import and test that.
3. **Python 3.15 can't run the audio extra.** onnxruntime has no 3.15 wheels, so the extra carries a `python_version < "3.15"` marker. The core still supports 3.15.
4. **cuBLAS may be enough for the GPU.** One report ran CTranslate2 4.9.1 on Windows with cuBLAS and without cuDNN, a 698 MB download ([#1726](https://github.com/SYSTRAN/faster-whisper/issues/1726)). It also found that the DLL folder must be on `PATH`. Task 5 checks both on this laptop before anything is built on them.
5. **Vocabulary hints must not come from your notes.** Feeding your notes to the transcriber would pull the transcript towards your mistakes and hide the conflicts the review looks for. Hints come only from `--vocab` or a setting.

6. **The comparison cache would go stale.** Its key holds the hash of the notes *file*, which is fine while the reader never changes. For Word and PDF, a better reader changes the lines but not the file, so old verdicts would point at the wrong lines. Task 1 keys it on the lines the model actually sees.

## Downloads that need the owner's approval

| When | What | Size |
|---|---|---|
| Task 1 | python-docx, lxml, pypdf | 5 MB |
| Task 5 | `audio` extra | about 100 MB |
| Task 5 | `audio-gpu` extra (cuBLAS and one library it needs) | about 630 MB |
| Task 5, only if cuBLAS alone fails | cuDNN 9 for CUDA 12 | 698 MB |
| Task 5 | Speech model `large-v3-turbo` | 1.6 GB |
| Task 10 | Speech models `distil-large-v3.5` and `small.en`, for the comparison | 2.0 GB |
| Task 10 | piper-tts and the `en_US-ljspeech-high` voice (trained on public-domain recordings) | about 150 MB |

That's about 4.5 GB, or 5.2 GB with cuDNN. The laptop has 34 GB free.

## What the owner does

- **Task 4, about 15 minutes:** paste the sample notes into Word, OneNote and Google Docs, and export each one. Only real exports show what these apps actually write. Word and OneNote are installed on the laptop.
- **Task 10:** keep the laptop plugged in during the benchmark.

## Global constraints

- **Unchanged from Phase 1:** Python 3.14, Ruff, mypy strict, 85% coverage, LF line endings, exit codes (`0` success, `1` bad input, `2` runtime unavailable), and one short lowercase line per commit with no attribution.
- **Core dependencies added:** `python-docx>=1.2.0`, `pypdf>=7.4.2`.
- **Extras:**
  - `audio`: `faster-whisper>=1.2.1` and `av>=18.1.1,<19`, both marked `python_version < "3.15"`.
  - `audio-gpu`: `noteninja[audio]` and `nvidia-cublas-cu12>=12.9.2.10,<12.9.3`, marked `python_version < "3.15" and platform_machine in "AMD64 x86_64" and sys_platform != "darwin"`. Version 12.9.3 has no Windows wheel.
- **Optional means optional:** no module imports `faster_whisper`, `ctranslate2`, `av` or `onnxruntime` at import time. Only `sources/whisper.py` and `sources/gpu.py` import them, inside functions.
- **Network:** `review` and `transcribe` never download anything. Only `noteninja audio pull` contacts Hugging Face, and only when you run it.
- **Speech models** are pinned to a revision:

| Name | Hugging Face repository | Revision |
|---|---|---|
| `large-v3-turbo` | `mobiuslabsgmbh/faster-whisper-large-v3-turbo` | `0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf` |
| `distil-large-v3.5` | `distil-whisper/distil-large-v3.5-ct2` | `9793ccc07920e0f830e1dba0343efcdf0ef8c903` |
| `small.en` | `Systran/faster-whisper-small.en` | `d1d751a5f8271d482d14ca55d9e2deeebbae577f` |

- **Review JSON:** `schema_version` stays 1. New fields have defaults, so Phase 1 reviews still load.
- **Gates for every task:** `uv run ruff check`, `uv run ruff format --check`, `uv run mypy`, `uv run pytest`.

## Review focus

Five cases the spec implies that would hurt a real user. Each has a test in the task named.

1. **Ollama still holds its model in GPU memory from an earlier review.** Expect NoteNinja to unload it before transcribing, and to continue on the CPU with a notice if memory still runs out. Task 7 `test_model_released_before_transcribing`, Task 6 `test_gpu_failure_falls_back_to_cpu`.
2. **Word notes with equations, text boxes, tables or tracked insertions.** python-docx's `paragraph.text` skips equations and insertions, which would turn written notes into false "missed" findings. Expect their text to be read. Task 2, `test_text_python_docx_skips`.
3. **Notes that are partly pictures:** ink, screenshots or scanned pages. Expect the review to name what it couldn't read. Tasks 2 and 3, `test_unread_*`.
4. **`noteninja transcribe lecture.mp3` next to an official `lecture.vtt`.** Expect a refusal, never an overwritten file. Task 8, `test_transcribe_keeps_existing_file`.
5. **Ollama is stopped when a one-hour recording is reviewed.** Expect the error at once, not after the transcription. Task 7, `test_model_checked_before_transcribing`.

## File map

| File | Responsibility | Task |
|---|---|---|
| `src/noteninja/domain.py`, `report/markdown.py` | Where a note is (line, page or heading), what couldn't be read | 1 |
| `src/noteninja/notes/blocks.py` | `Block`, and turning blocks into `NoteLine`s | 1 |
| `src/noteninja/notes/docx.py` | Word reader | 2 |
| `src/noteninja/notes/pdf.py` | PDF reader | 3 |
| `tests/fixtures/notes/exports/` | Real exports from the three apps | 4 |
| `src/noteninja/sources/gpu.py` | Finding and checking the CUDA libraries | 5 |
| `src/noteninja/sources/transcriber.py` | `Transcriber` interface, `Word`, `Transcription`, model registry | 6 |
| `src/noteninja/sources/whisper.py` | faster-whisper adapter | 6 |
| `src/noteninja/sources/media.py` | Words to segments, transcript cache | 7 |
| `src/noteninja/sources/vtt.py` | WebVTT writer | 8 |
| `evals/audio.py`, `evals/wer.py` | Synthetic audio, word error rate, benchmark | 10 |

---

## Part A: documents

### Task 1: Blocks and citations

Word files have no line numbers and PDFs have pages, so "line 29" would mean nothing to the reader.

**Files:**
- Create: `src/noteninja/notes/blocks.py`, `tests/test_blocks.py`
- Modify: `domain.py`, `report/markdown.py`, `files.py`, `pipeline/compare.py`, `tests/test_compare.py`, `pyproject.toml`, `uv.lock`, `tests/test_report_sections.py`

**Interfaces, produced:**
- `NoteLine.page: int | None = None`
- `Notes.numbering: Literal["line", "paragraph"] = "line"`
- `Notes.unread: tuple[str, ...] = ()`, for example `("2 images", "page 3")`
- `Block(text: str, heading: int | None = None, bullet: int | None = None, numbered: bool = False, page: int | None = None)`, a frozen dataclass. `bullet` is the nesting depth from 0
- `blocks_to_lines(blocks: Iterable[Block]) -> tuple[NoteLine, ...]`
- `files.read_file(path: Path) -> bytes`, taken out of `read_input`, with the same errors

- [ ] **Step 1:** Add the two core dependencies and run `uv sync`.
- [ ] **Step 2: Write the failing tests.** Blocks render as Markdown, so the prompts don't change:

```python
def test_blocks_become_markdown_lines() -> None:
    lines = blocks_to_lines([
        Block("TCP", heading=1),
        Block("Loss", heading=2, page=2),
        Block("timeout", bullet=0, page=2),
        Block("halves cwnd", bullet=1, page=2),
        Block("first step", bullet=0, numbered=True, page=2),
    ])
    assert [line.text for line in lines] == [
        "# TCP", "## Loss", "- timeout", "  - halves cwnd", "1. first step",
    ]
    assert lines[2].heading_path == ("TCP", "Loss")
    assert (lines[2].number, lines[2].page) == (3, 2)
```

  In the report tests, a cited note appears as:
  - Markdown or text: `line 29: "timeout -> cwnd halves"` (unchanged; the golden file must not change)
  - PDF: `page 2: "timeout -> cwnd halves"`
  - Word: `under "Detecting loss": "timeout -> cwnd halves"`, or `paragraph 29: "..."` with no heading above it

  Suggestions and "nothing in ..." use the same wording. When `unread` isn't empty, the header gains `- Not read from your notes: 2 images, page 3. Points written there may show as missed.`
  In the comparison tests, `test_cache_key_follows_parsed_lines`: two `Notes` with the same `sha256` but different lines make two model calls.
- [ ] **Step 3:** Run them and see them fail.
- [ ] **Step 4:** Implement. In the cache key, a hash of the numbered notes text replaces `notes_sha256`; comparisons cached by Phase 1 run once more. All citations go through one helper, `_where(notes: Notes, number: int) -> str`.
- [ ] **Step 5:** Run the gates. `tests/golden/review.md` is unchanged.
- [ ] **Step 6:** Commit: `cite pages and headings for notes without line numbers`

### Task 2: Word notes

**Files:**
- Create: `src/noteninja/notes/docx.py`, `tests/test_notes_docx.py`
- Modify: `src/noteninja/notes/__init__.py`, `tests/test_notes.py` (`test_unsupported_notes` uses `.odt` instead)

**Interfaces, produced:** `parse_docx(data: bytes, *, name: str) -> tuple[tuple[Block, ...], tuple[str, ...]]`, returning the blocks and what wasn't read. `read_notes` accepts `.docx` with `numbering="paragraph"`.

**Rules:**
- Walk every `w:p` in the document body in order, including those in tables, content controls and text boxes. Skip `mc:Fallback`, which repeats each text box.
- A paragraph's text is its `w:t` and `m:t` text, with `w:tab` and `w:br` as spaces, inside `w:ins` too. Deleted text (`w:del`) is left out.
- Equations: `m:f` becomes `a/b`, `m:sSup` `a^b`, `m:sSub` `a_b`. Any other structure is its text in order.
- Heading level: the `Title` style is 1. `Heading N`, or a style based on it, is N, and so is an outline level set on the paragraph.
- Lists come from `w:numPr` on the paragraph or its style. `w:ilvl` gives the depth; any format except `bullet` is numbered.
- A table row becomes one line, with cells joined by ` | `.
- Empty paragraphs are skipped.

- [ ] **Step 1: Write the failing tests.** Fixtures are built in the test with python-docx, adding raw XML where it has no API.
  - `test_headings_and_lists`: `Heading 1`, `Heading 2`, `List Bullet` and `List Number` give the same `heading_path`s and markers as the Markdown equivalent.
  - `test_heading_from_based_on_style`: a custom style based on `Heading 2` counts as level 2.
  - `test_text_python_docx_skips`: an equation `cwnd/2`, a tracked insertion, a text box and a content control each appear exactly once, and deleted text doesn't appear.
  - `test_table_rows`: a 2×2 table gives `"a | b"` and `"c | d"`.
  - `test_unread_images`: a document with two pictures gives `("2 images",)`.
  - `test_only_images`: raises `InputError` matching `no typed text`.
  - `test_broken_or_protected`: bytes that aren't a Word file raise `InputError` matching `isn't a Word file NoteNinja can open`, and the message mentions passwords and the old `.doc` format.
- [ ] **Step 2:** Run them and see them fail.
- [ ] **Step 3:** Implement `parse_docx` and register `.docx`.
- [ ] **Step 4:** Run the gates.
- [ ] **Step 5:** Commit: `read word notes`

### Task 3: PDF notes

A PDF stores positioned text, not structure, so headings and lists are worked out from font size, weight and position.

**Files:**
- Create: `src/noteninja/notes/pdf.py`, `tests/test_notes_pdf.py`, `tests/pdf_builder.py`
- Modify: `src/noteninja/notes/__init__.py`

**Interfaces, produced:**
- `parse_pdf(data: bytes, *, name: str) -> tuple[tuple[Block, ...], tuple[str, ...]]`
- `TextRun(page: int, x: float, y: float, size: float, bold: bool, text: str)` and `runs_to_blocks(runs: Sequence[TextRun]) -> tuple[Block, ...]`, so the layout rules can be tested without a PDF

**Rules:**
- Runs come from pypdf's `visitor_text`. The size is the font size times the vertical scale of the combined matrices; bold means the font name contains `Bold`.
- Runs whose `y` differs by less than half the font size form one line, ordered by `x`.
- Body size is the size used by the most characters. A line at 1.15 times that or more is a heading; the largest size is level 1, the next level 2, and everything smaller level 3.
- A fully bold body-size line of up to 12 words that doesn't end in a full stop is a heading one level below the smallest sized heading.
- A line starting with `•`, `◦`, `▪`, `‣`, `·`, `-`, `–`, `*`, or `o` followed by a space is a bullet; `1.` or `1)` is numbered. Depth comes from the order of the distinct indents.
- A line continues the one before when both are body size, it has no marker, the gap is at most 1.5 lines, and the line before is at least 80% as long as the page's longest line.
- The first or last line of a page is dropped when, digits aside, it repeats on every page of a file with two or more pages.

- [ ] **Step 1: Write the failing tests.** `tests/pdf_builder.py` writes small PDFs from `(x, y, size, font, text)` rows with pypdf's generic objects, so no PDF-writing library is needed.
  - `test_headings_from_size` and `test_bold_line_is_heading`
  - `test_bullets_and_depth`
  - `test_wrapped_bullet_is_one_line`: a bullet broken over two lines gives one block. Without this, a quote that spans the break fails the notes check.
  - `test_short_lines_stay_separate`
  - `test_page_footer_removed`: `Page 1` and `Page 2` are gone, and `line.page` is right.
  - `test_unread_page`: a page without text gives `("page 2",)`.
  - `test_scanned_pdf`: no text at all raises `InputError` matching `scanned or handwritten`.
  - `test_password`: a file with a user password raises `InputError` matching `password`.
  - `test_not_a_pdf`: raises `InputError`, never a pypdf error.
- [ ] **Step 2:** Run them and see them fail.
- [ ] **Step 3:** Implement and register `.pdf`.
- [ ] **Step 4:** Run the gates.
- [ ] **Step 5:** Commit: `read pdf notes`

### Task 4: Real export samples

**Files:**
- Create: `tests/fixtures/notes/exports/{word,google-docs,onenote}.{docx,pdf}`, `tests/fixtures/notes/exports/README.md` (how each was made, with app versions), `tests/test_note_exports.py`
- Modify: `README.md`, `docs/ROADMAP.md`

- [ ] **Step 1 (owner):** Put [the TCP notes](../../examples/tcp-congestion/notes.md) into each app, using its own heading and list buttons, and export to `.docx` and `.pdf`.
- [ ] **Step 2: Remove personal data.** Word and OneNote store the author's name. Clear the author, last-modified-by and company fields in all six files. `test_exports_have_no_personal_metadata` keeps it that way.
- [ ] **Step 3: Write the failing test,** once per file:

```python
@pytest.mark.parametrize("name", EXPORTS)
def test_export_matches_markdown(name: str) -> None:
    expected = {plain(line): line.heading_path for line in read_notes(TCP_NOTES).lines if plain(line)}
    actual = {plain(line): line.heading_path for line in read_notes(EXPORTS_DIR / name).lines}
    assert expected.keys() <= actual.keys()
    assert {text: actual[text] for text in expected} == expected
```

  `plain` removes list markers and applies `normalize`.
- [ ] **Step 4:** Fix the reader rules until all six pass. Each fix also gets a small test in Task 2's or 3's file. If an app doesn't export its headings in any usable form, record that in the test and the README instead of special-casing it.
- [ ] **Step 5:** Update the README's input table and the roadmap status for part A.
- [ ] **Step 6:** Run the gates. Then review the TCP lecture against `onenote.docx` with the real model and read the report.
- [ ] **Step 7:** Commit: `test real word, google docs and onenote exports`. Open the part A pull request and **stop for review**.

---

## Part B: audio

### Task 5: Prove the GPU setup

Everything after this depends on it, so it comes first.

**Files:**
- Create: `src/noteninja/sources/gpu.py`, `tests/test_gpu.py`
- Modify: `pyproject.toml` (extras, plus a mypy override with `ignore_missing_imports` and `follow_imports = "skip"` for the four audio packages, so results are the same with and without the extra), `uv.lock`

**Interfaces, produced:** `cuda_problem() -> str | None`: `None` when the GPU can be used, otherwise the reason in one sentence. It puts the `nvidia/*/bin` folders on `PATH`, checks `ctranslate2.get_cuda_device_count()`, and on Windows loads `cublas64_12.dll` with `ctypes`, because a missing DLL can end the process instead of raising an error.

- [ ] **Step 1:** Add the extras and run `uv sync --extra audio-gpu`.
- [ ] **Step 2: Try it by hand,** in the scratch folder: transcribe a short clip with `large-v3-turbo`, `device="cuda"`, `compute_type="int8_float16"` and word timestamps. Record the peak GPU memory, and that it returns to its starting level after `model.model.unload_model()`.
- [ ] **Step 3: Decide:**
  - It works with cuBLAS alone: continue.
  - It needs cuDNN: ask before the 698 MB download, then add `nvidia-cudnn-cu12` to `audio-gpu`.
  - Neither works: stop and report. Part B can still ship with CPU transcription only, if the owner agrees.
- [ ] **Step 4: Write the failing tests** with fake `ctranslate2` and DLL loaders: `test_no_gpu`, `test_missing_library_names_the_fix` (the reason contains `uv sync --extra audio-gpu`), `test_ready`, `test_folders_added_to_path_once`.
- [ ] **Step 5:** Implement and run the gates.
- [ ] **Step 6:** Commit: `add audio extras and gpu check`

### Task 6: Transcriber interface and faster-whisper adapter

**Files:**
- Create: `src/noteninja/sources/transcriber.py`, `src/noteninja/sources/whisper.py`, `tests/test_whisper.py`, `tests/test_audio_decoding.py`
- Modify: `errors.py`, `config.py`, `.env.example`, `domain.py`, `tests/conftest.py`

**Interfaces, produced:**
- `Word(start: float, end: float, text: str)`
- `Transcription(words: tuple[Word, ...], info: TranscriptionInfo)`
- `domain.TranscriptionInfo(model: str, revision: str, language: str, device: Literal["cuda", "cpu"], fallback_reason: str | None = None)`
- `class Transcriber(Protocol)`:
  - `check() -> None`: cheap; raises `AudioUnavailableError` if the extra or the model is missing
  - `transcribe(path: Path, on_progress: Callable[[int, int], None] | None = None) -> Transcription`: progress in whole seconds
- `FakeTranscriber(words, *, error=None)`, which records its calls
- `WhisperTranscriber(settings: Settings, *, load_model=..., gpu_problem=cuda_problem)`
- `pull_model(settings: Settings) -> None`
- `AudioUnavailableError(NoteNinjaError)`, exit code 2

**New settings:**

| Setting | Default | Meaning |
|---|---|---|
| `NOTENINJA_AUDIO_MODEL` | `large-v3-turbo` | Speech model, one of the three pinned names. Task 10 confirms the default |
| `NOTENINJA_AUDIO_DEVICE` | `auto` | `auto`, `cuda` or `cpu` |
| `NOTENINJA_LANGUAGE` | `en` | Language spoken in the recording |
| `NOTENINJA_VOCABULARY` | empty | Comma-separated course terms, at most 300 characters |

**Fixed options:** `beam_size=5`, `word_timestamps=True`, `vad_filter=True`, `condition_on_previous_text=False` (so one error isn't repeated for the rest of the lecture), and the vocabulary as `hotwords`. Compute type is `int8_float16` on the GPU and `int8` on the CPU.

- [ ] **Step 1: Write the failing tests** with a stub model:
  - `test_options_passed_to_model`: the options above, the pinned revision, and `local_files_only=True`.
  - `test_telemetry_off_before_import`: `ORT_DISABLE_TELEMETRY`, `HF_HUB_DISABLE_TELEMETRY` and `HF_HUB_OFFLINE` are `"1"` when the import happens.
  - `test_extra_missing`: the message contains `uv sync --extra audio`. On Python 3.15 it says audio needs Python 3.14.
  - `test_model_missing`: the message contains `noteninja audio pull`.
  - `test_gpu_failure_falls_back_to_cpu`: a stub that raises `RuntimeError("CUDA failed with error out of memory")` halfway gives complete CPU words, none twice, and a `fallback_reason`.
  - `test_forced_gpu_does_not_fall_back`: with `cuda` set, the same failure raises `AudioUnavailableError`.
  - `test_model_unloaded_afterwards`, also after an error.
  - `test_language_needs_multilingual_model`: `fr` with `small.en` or `distil-large-v3.5` raises `InputError`.
  - `test_vocabulary_too_long`: a settings error, never silent shortening.
- [ ] **Step 2: Write the decoding tests,** which need the extra but no model. They encode a two-second tone with PyAV as `.mp3`, `.wav`, `.m4a` and `.mp4`, and check that `decode_audio` returns 2 seconds, within 0.1. This is the test that catches a PyAV update breaking faster-whisper. Without the extra they are skipped, unless `NOTENINJA_REQUIRE_AUDIO=1` is set, when a missing extra is a failure.
- [ ] **Step 3:** Run them and see them fail.
- [ ] **Step 4:** Implement. The message for a file that can't be decoded or has no audio track is an `InputError` naming the file.
- [ ] **Step 5:** Run the gates with and without the extra.
- [ ] **Step 6:** Commit: `add local transcription`

### Task 7: Recordings in the review pipeline

**Files:**
- Create: `src/noteninja/sources/media.py`, `tests/test_media.py`
- Modify: `pipeline/review.py`, `llm/client.py`, `llm/fake.py`, `llm/ollama_client.py`, `domain.py`, `report/markdown.py`, `tests/test_review.py`, `tests/test_ollama_client.py`

**Interfaces:**
- Consumes: Task 6's `Transcriber`, `Word` and `Transcription`
- Produces:
  - `MEDIA_SUFFIXES = (".mp3", ".wav", ".m4a", ".mp4")`
  - `words_to_segments(words: Sequence[Word]) -> tuple[Segment, ...]`
  - `transcribe_lecture(path, transcriber, cache, settings, *, before_run=None, on_progress=None) -> tuple[Transcript, TranscriptionInfo]`. `before_run` is called only when the cache has no entry
  - `run_review(..., transcriber: Transcriber | None = None)`
  - `LLMClient.release() -> None`: frees the model's memory and never raises. For Ollama it's a `generate` call with an empty prompt and `keep_alive=0`
  - `ReviewMeta.transcription: TranscriptionInfo | None = None`

**Rules:**
- A new segment starts after a word ending in `.`, `?` or `!` once the segment has 3 words, after a pause over 1.5 s, or before the segment would pass 30 words or 10 s. Whisper's times can overlap slightly, so each start is moved up to the previous end where needed.
- Words don't go through `clean_segments`: its roll-up rule is for captions and would delete words a lecturer really repeated.
- Cache stage `transcribe`. The key holds the file's SHA-256 (read in chunks, as videos can be over 1 GB), model, revision, language, vocabulary and the fixed options. The device is left out, so a transcript made on the GPU is reused on the CPU.
- Order in `run_review` for a recording: read the notes, `transcriber.check()`, `client.describe()`, transcribe, then the existing steps.
- The report header names the speech model and says that a transcript can contain mishearings.

- [ ] **Step 1: Write the failing tests:**
  - `test_segments_split_at_sentences_pauses_and_length`
  - `test_overlapping_word_times`, and a Hypothesis test that every word appears once, in order, in a valid `Transcript`
  - `test_second_run_uses_cache`: the transcriber runs once, and `before_run` isn't called the second time
  - `test_changed_vocabulary_is_a_new_entry`
  - `test_no_speech`: no words raises `InputError` matching `no speech`
  - `test_model_checked_before_transcribing`: with Ollama down, the transcriber is never called
  - `test_model_released_before_transcribing`
  - `test_captions_never_touch_the_transcriber`
  - `test_release_request`: the adapter sends `keep_alive: 0`, and a connection error is ignored
- [ ] **Step 2:** Run them and see them fail.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the gates.
- [ ] **Step 5:** Commit: `review recordings`

### Task 8: Commands

**Files:**
- Create: `src/noteninja/sources/vtt.py`, `tests/test_vtt.py`
- Modify: `cli.py`, `tests/test_cli.py`

**Interfaces, produced:** `render_vtt(transcript: Transcript) -> str`, and `cli.make_transcriber(settings) -> Transcriber`, which tests replace.

| Command | What it does |
|---|---|
| `noteninja review lecture.mp3 notes.docx` | As before, with a "Transcribing" progress bar and `--vocab "cwnd, ssthresh"` |
| `noteninja transcribe LECTURE` | Writes `<name>.vtt` to the current folder. Options: `--out`, `--overwrite`, `--vocab`, `--no-cache` |
| `noteninja audio pull` | Prints the model's name, source and size, then downloads it |
| `noteninja doctor` | Also reports the audio extra, the speech model, and GPU or CPU with the reason. Missing audio support is information, not a failure |

- [ ] **Step 1: Write the failing tests:**
  - `test_vtt_round_trip`: `read_lecture` on the rendered file gives the same segments, including text with `&`, `<` and `-->`, and times past one hour.
  - `test_transcribe_writes_vtt`
  - `test_transcribe_keeps_existing_file`: exit 1, the file is unchanged, and the message names `--overwrite`.
  - `test_review_recording`: a fake transcriber and model give both reports.
  - `test_fallback_notice`: the reason for using the CPU is printed.
  - `test_review_without_audio_extra`: exit 2 with the install command.
  - `test_doctor_without_audio_extra`: exit 0.
  - `test_audio_pull`: shows the size before the download starts.
- [ ] **Step 2:** Run them and see them fail.
- [ ] **Step 3:** Implement, then run the gates.
- [ ] **Step 4:** Commit: `add transcribe and audio pull commands`

### Task 9: CI with and without audio

**Files:** Modify `.github/workflows/ci.yml`

- [ ] **Step 1:** Keep the three core jobs as they are; they now prove that the core works without the extra. Add an `audio` job on Ubuntu and Windows with Python 3.14: `uv sync --locked --extra audio`, mypy, and pytest with `NOTENINJA_REQUIRE_AUDIO=1`. It downloads no model.
- [ ] **Step 2:** Push and confirm that all five jobs pass and that the decoding tests ran in the `audio` jobs.
- [ ] **Step 3:** Commit: `test the audio extra in ci`

### Task 10: Synthetic audio and word error rate

**Files:**
- Create: `evals/audio.py`, `evals/wer.py`, `evals/datasets/v0/*/vocabulary.txt`, `evals/TRANSCRIPTION.md`, `evals/results/<date>-transcription.json`, `tests/evals/test_wer.py`
- Modify: `evals/__main__.py`, `.gitignore` (`evals/audio-files/`), `config.py` if the default changes

**Interfaces, produced:**
- `word_error_rate(reference: str, hypothesis: str) -> float`: word-level edit distance with RapidFuzz, after case folding, removing punctuation and writing number words up to twenty as digits. No extra dependency
- `python -m evals audio`: makes the recordings; `python -m evals transcription`: measures

- [ ] **Step 1: Write the failing tests:** identical text gives 0; one wrong word in four gives 0.25; `"Sixteen, segments!"` equals `"16 segments"`; an empty reference raises `ValueError`.
- [ ] **Step 2:** Generate MP3s of the three eval lectures and the TCP example with Piper. Make a noisy copy of each (white noise at 10 dB below the speech), since clean synthetic speech is easier than a real lecture hall.
- [ ] **Step 3: Measure** each model on clean and noisy audio: word error rate, speed on the GPU, and peak GPU memory. For the winner, also measure CPU speed on one lecture, and how many vocabulary terms are right with and without `--vocab`.
- [ ] **Step 4: Choose the default:** the lowest error rate on noisy audio among models that run at least 5 times faster than real time on the GPU. If two are within 0.5 percentage points, take the smaller download.
- [ ] **Step 5:** Write `evals/TRANSCRIPTION.md`, and say plainly that one synthetic voice is an easier test than real recordings.
- [ ] **Step 6:** Commit the code first (`add transcription benchmark`), then the results (`add transcription results`).

### Task 11: Example, docs and final checks

**Files:** `examples/tcp-congestion/{lecture.mp3,notes.docx}`, its `README.md`, `README.md`, `docs/{ARCHITECTURE,CONCEPT,ROADMAP}.md`

- [ ] **Step 1:** Add the TCP recording (mono MP3 at 32 kbps, about 2.5 MB) and the OneNote export as example inputs.
- [ ] **Step 2: Run the demo** on the laptop with the GPU: `uv run noteninja review examples/tcp-congestion/lecture.mp3 examples/tcp-congestion/notes.docx`. Compare its findings with the captions review, and record the differences and the time in the example's README.
- [ ] **Step 3:** Run it with `NOTENINJA_AUDIO_DEVICE=cpu`, then with GPU setup removed (`uv sync --extra audio`).
- [ ] **Step 4 (owner):** Run the demo once with Wi-Fi off. This also closes the open Phase 1 item.
- [ ] **Step 5: Update the docs:**
  - README: inputs, audio setup, a short Windows GPU section, and a reminder to use only recordings you may process.
  - ARCHITECTURE: §2, §3, §4.1, §6–§8, §12, §14 and §15.
  - ROADMAP: tick what was measured, and state what wasn't.
- [ ] **Step 6:** Check a fresh clone with and without the extra, and review the whole branch.
- [ ] **Step 7:** Commit: `document audio and update the roadmap`. Open the part B pull request and **stop for review**.

---

## Done criteria

| Roadmap criterion | Task |
|---|---|
| `review lecture.mp3 notes.docx` works end to end on the GPU | 11 |
| The CPU fallback works and has a test | 6, 11 |
| Word error rate on synthetic audio is recorded | 10 |
| `.docx` and `.pdf` keep headings and lists, with a test per app export | 2, 3, 4 |
| The core works without the `audio` extra, and CI checks both | 9 |
| Tests, Ruff, mypy and CI pass; CI uses a stub for the model | every task, 9 |

## Not in this phase

- **Better findings.** Phase 1's main weakness (65% of findings right, 42% of removed points caught) is in the prompts, not the inputs, and more formats won't fix it. It should be the next piece of work after this phase, before the review UI.
- Handwriting, scans and slides (Phase 4), other audio formats, speaker names, live recording, and marking low-confidence words.
