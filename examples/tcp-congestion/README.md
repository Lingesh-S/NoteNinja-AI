# Example: TCP congestion control

A made-up lecture of about 10 minutes on TCP congestion control, and a student's notes on it. Both were written for this repository.

| File | What it is |
|---|---|
| [lecture.vtt](lecture.vtt) | Captions for the lecture: 1,440 words in 116 cues of 4 to 7 seconds |
| [lecture.mp3](lecture.mp3) | The same lecture as a recording, spoken by [Piper](https://github.com/OHF-voice/piper1-gpl), an open-source voice |
| [vocabulary.txt](vocabulary.txt) | Course terms to help the speech model |
| [notes.md](notes.md) | The student's notes, with problems planted on purpose |
| [notes.docx](notes.docx) | The same notes saved by Word |
| [review.md](review.md) | What NoteNinja found from the captions and `notes.md`, generated with the default model |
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

This is the result for `qwen3.5:4b` on 2026-12-19. It's a small local model, and it shows:

- **Caught:**
  - the planted conflict (`timeout -> cwnd halves`);
  - the missing receiver-window cap, and that the notes never mention flow control, which is a fair gap.
- **Missed:** it judged both the fast-retransmit trigger and the slow-start doubling as covered.
- **Wrong suggested fixes:** the conflict is right, but it's reported three times (once for each moment the lecture repeats the rule), and each suggested fix is backwards or garbled. Trust the lecture quote, not the suggestion.
- **False alarms:** it flags line 33 (fast recovery) as a conflict, although that line is correct. The PARTIAL finding's suggestion is also wrong.
- **Set aside:** the evidence checks dropped 6 findings before they reached the review.

The evaluation harness measures this across more lectures. See [the results](../../evals/RESULTS.md).

## From the recording instead

The recording and the Word notes give a similar review (2026-12-29, `large-v3-turbo` for speech, `qwen3.5:4b` for the review):

- **Caught:** the planted conflict, this time once instead of three times, and the missing receiver window.
- **Missed:** the fast-retransmit trigger and the slow-start doubling, as with the captions.
- **False alarm:** it flags `loss at 20 -> ssthresh = 10`, which is correct.
- **Time:** 3 min 47 s on a laptop with an RTX 4050, of which the transcription took 26 s. Another program was busy on the CPU, so it can be a little faster.

## Run it yourself

```bash
uv run noteninja review examples/tcp-congestion/lecture.vtt examples/tcp-congestion/notes.md
```

With the [audio setup](../../README.md#review-a-recording):

```bash
uv run noteninja review examples/tcp-congestion/lecture.mp3 examples/tcp-congestion/notes.docx --vocab "cwnd, ssthresh, rwnd, AIMD, RTT, MSS, ACKs, CUBIC, BBR"
```
