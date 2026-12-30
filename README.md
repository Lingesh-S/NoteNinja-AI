# NoteNinja

[![ci](https://github.com/Lingesh-S/NoteNinja-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/Lingesh-S/NoteNinja-AI/actions/workflows/ci.yml)

**Your notes, reviewed.** NoteNinja compares the notes you took with the lecture you took them from. It shows what you missed and what you wrote down differently, and links every finding to the moment in the recording. Later phases add a drill on just those gaps. Everything runs on your own computer with free, open-source models.

> **Status: Phase 1 done.** The command-line review compares a lecture recording or its captions with Markdown, text, Word or PDF notes, and four open models are benchmarked. The results don't meet the accuracy targets yet. See the [benchmark](#benchmark) and [roadmap](docs/ROADMAP.md).

## Why

In a live lecture you can't write everything down. Checking your notes against the recording means rewatching the whole thing, so gaps stay hidden until the exam.

Most AI study tools solve this by writing the notes for you. A CSCW 2025 study ([Chen et al.](https://arxiv.org/abs/2509.03392)) found that fully automated AI notes led to the lowest test scores, even though participants preferred them. NoteNinja takes the other route: you keep writing your own notes, and it reviews them.

## What a review looks like

This is from a real review by the default model for the [TCP congestion control example](examples/tcp-congestion/), whose notes have mistakes planted on purpose:

```markdown
### CONFLICT · high importance · 8:06-8:22

- Lecture: "every year people get it wrong on the exam. A timeout does not halve the window. A timeout resets the window to one segment. Halving is the reaction to three duplicate ACKs."
- Your notes: line 29: "timeout -> cwnd halves"
- Suggested: line 29: "Change 'A timeout resets the window to one segment' to 'A timeout cuts the window in half'."
- Why: The lecture indicates the window is halved on a timeout, whereas the teaching point claims it resets to one segment.

### MISSED · high importance · 1:11-1:31

- Lecture: "The receiver advertises rwnd in every acknowledgement it sends back. It is saying, here is how much free buffer space I have left. The receiver window caps all of this, so the sender can never have more unacknowledged data in flight than the smaller of the two windows allows."
- Your notes: nothing found
- Suggested: "Add: - Sender uses min(cwnd, rwnd) to limit unacknowledged data"
- Why: The notes do not mention that the receiver advertises rwnd in ACKs or that sender data is capped by min(cwnd, rwnd).
```

Both findings are real: the notes say a timeout halves the window, and they leave out the receiver window. But the conflict's suggested fix is **backwards**, which is why every finding quotes the lecture: check the quote, not the suggestion. The model also missed two planted gaps and raised one false conflict. The [example's README](examples/tcp-congestion/README.md) goes through all of it, and the [benchmark](#benchmark) measures this across more lectures.

## How it works

1. The lecture transcript is split into short, overlapping time windows.
2. A local model lists the teaching points in each window, each with an exact quote.
3. A second step compares every point with your notes and labels it covered, partial, missed or conflict.
4. Plain code then checks the evidence:
   - every quote must appear in the transcript;
   - timestamps come from where the quote was found, never from the model;
   - cited note lines must exist, and a verdict without evidence is dropped.
5. You get a short, ranked review in Markdown, plus the full result as JSON.

NoteNinja isn't a chatbot and doesn't use retrieval. It checks every part of the lecture, and you can trace every finding back to its source. The details are in [ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Local, free and private

- **Open-weight models through [Ollama](https://ollama.com).** The default is `qwen3.5:4b`, a 3.3 GB download.
- **Nothing leaves your machine.** There are no paid APIs, no accounts, no API keys and no telemetry. If you point NoteNinja at an Ollama server on another machine, it warns you that your notes will be sent there.
- **Target hardware:** a laptop with a 6 GB NVIDIA GPU (RTX 4050 class) and 16 GB of RAM. Without a GPU it falls back to the CPU, which is much slower and hasn't been measured yet; if model calls time out, raise `NOTENINJA_TIMEOUT_SECONDS`.

## Getting started

You need [uv](https://docs.astral.sh/uv/getting-started/installation/), which also installs the right Python version, and [Ollama](https://ollama.com/download), running on the same machine.

```bash
git clone https://github.com/Lingesh-S/NoteNinja-AI.git
cd NoteNinja-AI
uv sync
ollama pull qwen3.5:4b
uv run noteninja doctor
```

`doctor` checks that Ollama is running and that the model is pulled. If something is missing, it says what to run.

### Review your notes

```bash
uv run noteninja review examples/tcp-congestion/lecture.vtt examples/tcp-congestion/notes.md
```

This writes `notes.review.md` and `notes.review.json` to the current folder. On the RTX 4050 laptop, a 10-minute lecture takes a few minutes the first time. Model results are cached, so running the same review again is almost instant.

| Input | Formats |
|---|---|
| Lecture | Recording (`.mp3`, `.wav`, `.m4a` or `.mp4`, after [the audio setup](#review-a-recording)), WebVTT captions (`.vtt`), SubRip captions (`.srt`), or a transcript (`.txt`) with a `[mm:ss]` or `[hh:mm:ss]` time at the start of each line |
| Notes | Markdown (`.md`, `.markdown`), plain text (`.txt`), Word (`.docx`) or typed PDF (`.pdf`) |

Notes from other apps:

- **Notion:** export the page as Markdown.
- **Google Docs:** download as Word, Markdown or PDF.
- **OneNote:** export the page as Word or PDF.

Word files and a PDF printed from a browser are tested with [real exports](tests/fixtures/notes/exports/README.md). Google Docs and OneNote exports are not tested yet, so check that the report quotes your notes correctly.

Prefer Word over PDF when you can choose. A Word file says what is a heading or a list; in a PDF, NoteNinja has to work that out from the layout. In both, a short line in bold counts as a heading.

What isn't read:

- **Handwriting, pictures and scanned pages.** The report says when your notes contain some. The exception is ink that an app saved in a PDF as plain drawn lines, which NoteNinja can't tell from a border or a diagram, so the report doesn't mention it.
- **Columns in a PDF.** Pages with columns side by side, and tables whose cells wrap over several lines, are read straight across, which mixes up the text. Use the Word version of those notes.

A finding points to a line in Markdown and text notes, a page in a PDF, and the heading above the note in a Word file.

| Option | What it does |
|---|---|
| `--out PATH` | Where to write the Markdown review |
| `--json PATH` | Where to write the JSON review |
| `--model TAG` | Use another Ollama model for this run |
| `--max-findings N` | How many findings the main list shows (default 15) |
| `--vocab TERMS` | Course terms for the speech model, such as `"cwnd, ssthresh"` |
| `--no-cache` | Don't read or write cached model results |

`uv run noteninja cache clear` deletes the cached results. The exit code is 0 when the review is written, 1 for a problem with the input files, and 2 when the model can't be used.

### Review a recording

If the lecture has official captions, use those: they are quicker, and usually more accurate. If it doesn't, NoteNinja can transcribe the recording on your computer. That needs an optional install and a speech model (1.6 GB):

```bash
uv sync --extra audio-gpu        # for an NVIDIA GPU; about 0.7 GB
uv sync --extra audio            # without one; about 0.1 GB, and slower
uv run noteninja audio pull
uv run noteninja review lecture.mp3 notes.docx --vocab "cwnd, ssthresh"
```

- **Python 3.14 only.** One of the libraries doesn't support Python 3.15 yet.
- **NVIDIA GPU:** `audio-gpu` includes the CUDA library that transcription needs, so there is no separate CUDA install; you only need a current NVIDIA driver. This is tested on Windows; on Linux it should work but hasn't been tried. `uv run noteninja doctor` says whether the GPU will be used, and if not, why. If the GPU fails, NoteNinja uses the CPU and tells you. If `doctor` says a library can't be loaded, install the [Visual C++ Redistributable](https://aka.ms/vs/17/release/vc_redist.x64.exe).
- **Speed:** about 2 minutes for an hour of lecture on an RTX 4050 laptop GPU, before the review itself. Without a GPU, expect about 45 minutes, or 30 with the smaller `small.en` model.
- **Accuracy:** about 3 words in 100 were wrong in [our test](evals/TRANSCRIPTION.md), which used one clear computer voice. Expect more in a real lecture hall.
- **Course terms** passed with `--vocab` help with names and abbreviations: 89% of them came out right in the test, against 68% without.
- **Correcting mishearings:** `uv run noteninja transcribe lecture.mp3` writes `lecture.vtt`. Correct it in a text editor, then review that file.
- **Other languages:** set `NOTENINJA_LANGUAGE`, for example to `fr`. Only English is tested. Languages written without spaces between words, such as Chinese, Japanese and Thai, don't work yet.
- **The transcript is cached,** so reviewing the same recording again skips this step.

Only use recordings you're allowed to process. NoteNinja never uploads them.

### Settings

Every setting can be changed with an environment variable or a `.env` file. Copy [.env.example](.env.example) to `.env` and uncomment what you need; it lists every setting with its default. For example, `NOTENINJA_MODEL` picks the model and `NOTENINJA_CACHE_DIR` moves the cache.

## Benchmark

Four small open models, each reviewing 9 cases made from 3 synthetic lectures, on a laptop with a 6 GB RTX 4050 (2026-12-19):

| Model | Findings right / wrong | Removed points caught | Changed facts caught | Minutes per lecture hour |
|---|---|---|---|---|
| **`qwen3.5:4b` (default)** | 11 / 6 | 5 of 12 | 6 of 9 | 22 |
| `ministral-3:3b` | 8 / 1 | 7 of 12 | 1 of 9 | 19.5 |
| `phi4-mini` | 2 / 1 | 2 of 12 | 0 of 9 | about 15 |
| `granite4:3b` | none reported | 0 of 12 | 0 of 9 | about 9 |

The targets are 85% of findings right, 75% of removed points caught, 60% of changed facts caught and 15 minutes per lecture hour. `qwen3.5:4b` meets only the changed-facts target. `ministral-3:3b` is more often right but almost never notices a fact you wrote down wrong, so `qwen3.5:4b` stays the default. The dataset is small, so read these as a first baseline. Full results and notes are in [RESULTS.md](evals/RESULTS.md).

## Development

```bash
uv run pytest
uv run ruff check
uv run ruff format --check
uv run mypy
uv run pre-commit install
```

`pytest` runs the unit, property, pipeline and CLI tests with a fake model, so it needs no Ollama, and fails below 85% coverage. One integration test runs the whole pipeline against the real model: `uv run pytest -m ollama --no-cov`. CI runs the checks on Ubuntu and Windows with Python 3.14, with and without the audio extra, and on Ubuntu with Python 3.15.

### Evaluation

`evals/datasets/v0/` holds three synthetic lectures. Each comes with complete notes, notes with four points removed and notes with three facts changed, and labels for every change. The harness reviews every case and scores the findings against the labels:

```bash
uv run python -m evals run --model qwen3.5:4b
uv run python -m evals report
```

`run` reviews every case with seeds 1, 2 and 3 (pick others with `--seed`, repeated) and saves the raw scores to `evals/results/`. `report` rebuilds the summary table in `evals/RESULTS.md`.

## Roadmap

| Phase | What you get | Status |
|---|---|---|
| 1 | Review captions (`.vtt`, `.srt`) against Markdown or text notes from the command line; evaluation harness; open-model benchmark | Done |
| 2 | Audio and video with local transcription; Word and PDF notes, covering Word, Google Docs and OneNote exports | In review |
| 3 | Local review UI: jump to each moment, accept suggested fixes | Planned |
| 4 | Handwritten notes and slides | Planned |
| 5 | Gap drills with spaced repetition and Anki export | Planned |
| 6 | Course dashboard and an MCP server | Planned |

Each phase ships with tests, linting, CI and a demo. [ROADMAP.md](docs/ROADMAP.md) lists the deliverables and done criteria for every phase.

## Tech stack

Python 3.14, uv, Ollama, Pydantic, Typer, RapidFuzz, pytest, Hypothesis, Ruff, mypy (strict) and GitHub Actions. Recordings use faster-whisper. Later phases add FastAPI with htmx, and FSRS. Versions and the reasons for each choice are in [CONCEPT.md](docs/CONCEPT.md#9-tech-stack).

## Documentation

- [Concept](docs/CONCEPT.md): the problem, research, alternatives considered and decisions
- [Speech model test](evals/TRANSCRIPTION.md): errors, speed and memory of three speech models
- [Architecture](docs/ARCHITECTURE.md): components, data flow, interfaces and testing
- [Roadmap](docs/ROADMAP.md): phases, deliverables and done criteria

## License

[MIT](LICENSE). Made by Lingesh S ([@Lingesh-S](https://github.com/Lingesh-S)).
