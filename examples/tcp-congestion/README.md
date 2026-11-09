# Example: TCP congestion control

A made-up, 10-minute lecture on TCP congestion control, and a student's notes on it. Both were written for this repository.

| File | What it is |
|---|---|
| [lecture.vtt](lecture.vtt) | Captions for the lecture: 1,440 words in 116 cues of 4 to 7 seconds |
| [notes.md](notes.md) | The student's notes, with problems planted on purpose |
| [review.md](review.md) | What NoteNinja found, generated with the default model |
| [review.json](review.json) | The same review as JSON |

## What's planted in the notes

| Kind | In the notes | What the lecture says |
|---|---|---|
| Conflict | `timeout -> cwnd halves` | On a timeout, cwnd drops back to one segment and slow start begins again. Halving is the reaction to three duplicate ACKs |
| Missed | Nothing about the receiver window | The receiver window caps the data in flight: the sender uses the smaller of cwnd and rwnd |
| Missed | Duplicate ACKs are listed as a signal, but not what three of them trigger | Three duplicate ACKs trigger a fast retransmit, without waiting for a timer |
| Partial | Slow start "grows quickly" | In slow start the congestion window doubles every round trip |

Everything else in the notes matches the lecture, so other findings are worth reading critically: they're either real gaps or the model's mistakes.

## How the default model did

This is the result for `qwen3.5:4b` on 2026-11-09:
- **Caught:** the conflict and the missing receiver-window cap. It also flagged that the notes never mention flow control, which is a fair gap.
- **Missed:** it judged the fast-retransmit trigger and the slow-start doubling as covered.
- **Grounding:** all 46 quotes it extracted were found in the transcript.
- **Set aside:** 17 points it called covered without citing a note line were dropped by the evidence checks.

The evaluation harness measures this across more lectures, and the results guide prompt and model changes.

## Run it yourself

```bash
uv run noteninja review examples/tcp-congestion/lecture.vtt examples/tcp-congestion/notes.md
```
