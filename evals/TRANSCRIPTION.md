# How well the speech models hear

Three open speech models, each transcribing the four synthetic lectures (37 minutes in all), clean and with white noise 10 dB below the speech. Measured on 2026-12-29 on a laptop with an NVIDIA RTX 4050 (6 GB), Windows 11 and faster-whisper 1.2.1.

| Model | Course terms given | Errors, clean | Errors, noisy | Terms right | Times real time | GPU memory added |
|---|---|---|---|---|---|---|
| **`large-v3-turbo` (default)** | no | 2.7% | 2.9% | 146 of 214 | 31 | 1.1 GB |
| `large-v3-turbo` | yes | 2.2% | 2.3% | 191 of 214 | 33 | 1.1 GB |
| `small.en` | no | 3.8% | 3.7% | 136 of 214 | 28 | 0.5 GB |
| `distil-large-v3.5` | no | 8.2% | 21.0% | 114 of 214 | 24 | 1.1 GB |

- **Errors** are the wrong, missing and extra words as a share of the words really said. Case, punctuation and "25" against "twenty five" don't count. Spelling does, so "minimize" for "minimise" is an error for every model.
- **Terms right** counts how often course terms such as `ssthresh` were written correctly.
- **Times real time** includes loading the model: at 31, an hour of lecture takes about 2 minutes.

**Without a GPU** (the clean TCP lecture only, on 2026-12-30, with a few other programs running):

| Model | Errors | Terms right | Times real time | For an hour of lecture |
|---|---|---|---|---|
| `large-v3-turbo` | 4.7% | 24 of 40 | 1.3 | about 45 minutes |
| `small.en` | 5.4% | 21 of 40 | 2.1 | about 30 minutes |

On the GPU the same recording gave 4.2% and 5.6%, so the CPU is slower, not worse.

**A full lecture:** the four recordings played twice in a row, 75 minutes, took 3 minutes 13 seconds with `large-v3-turbo` on 2026-12-30, with 2.4% errors, while another program was also using the GPU. NoteNinja used at most 2.4 GB of the computer's memory.

## What this decided

- **The default is `large-v3-turbo`.** The rule, set before measuring, was the fewest errors on noisy audio among models that run at least 5 times faster than real time on the GPU.
- **Course terms are worth giving.** With `--vocab`, terms written correctly rose from 68% to 89%.
- **Avoid `distil-large-v3.5` here.** It left out whole passages without any sign. In one recording we checked by hand, up to 60 words were missing at a time, with or without the step that detects speech. For a tool that looks for gaps, that is the worst kind of error. Its last three recordings also ran at half speed, for a reason we didn't find, so its speed is less certain.

## Read these numbers with care

- **One computer voice is an easy test.** The recordings use a single clear synthetic voice (Piper, `en_US-ljspeech-high`). Real lectures have accents, echo, pauses, questions from the room and a distant microphone, so expect more errors.
- Each recording was transcribed once per model.
- The noise is steady white noise, not the sounds of a lecture hall.

## Repeat it

```bash
uv sync --extra audio-gpu
uv run noteninja audio pull    # once per model, with NOTENINJA_AUDIO_MODEL set
uv run python -m evals audio
uv run python -m evals transcription
```

`audio` makes the recordings in `evals/audio-files/`, which isn't committed, and downloads the voice (114 MB) the first time. The figures for each recording are in [2026-12-29-transcription.json](results/2026-12-29-transcription.json).
