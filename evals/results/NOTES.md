## Notes on the 2026-12-19 run

- Hardware: a laptop with an NVIDIA RTX 4050 (6 GB) and 16 GB of RAM, Windows 11, Ollama 0.40.24, on AC power.
- `qwen3.5:4b` ran seeds 1 and 2. All 9 cases came out identical (temperature 0), so the other models ran seed 1 only.
- `ministral-3:3b` and `phi4-mini` don't fit entirely on the 6 GB GPU at a 16K context: Ollama put about 17% and 20% of them on the CPU. Their speeds include that.
- `granite4:3b` reported no findings at all, so it has no precision.
- A first hour-long timing of `qwen3.5:4b` was started on battery and never finished; the figure above is from a rerun on AC power.
- The dataset is small: 12 removed points and 9 changed facts. A difference of one or two findings moves these numbers a lot.

### Findings on the dataset

| Model | Right | Wrong | Removed points caught | Changed facts caught |
|---|---|---|---|---|
| granite4:3b | 0 | 0 | 0 of 12 | 0 of 9 |
| ministral-3:3b | 8 | 1 | 7 of 12 | 1 of 9 |
| phi4-mini | 2 | 1 | 2 of 12 | 0 of 9 |
| qwen3.5:4b | 11 | 6 | 5 of 12 | 6 of 9 |

### Default model

The rule above picks `ministral-3:3b`, the only model reaching 0.85 precision. The default stays `qwen3.5:4b` instead: finding facts the notes got wrong is half of what NoteNinja does, and `ministral-3:3b` caught 1 of 9 changed facts against 6 of 9. Each finding quotes the lecture, so a false one is quick to dismiss, while a missed wrong fact stays in the notes.
