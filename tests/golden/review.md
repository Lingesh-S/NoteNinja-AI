# NoteNinja review: notes.md

- Lecture: `lecture.vtt` · Notes: `notes.md`
- Model: `fake` (digest `fake-digest`) · Created: 2026-11-01T10:00:00+00:00

**4 teaching points:** 1 covered, 0 partial, 1 missed, 1 conflict. 1 finding dropped by checks. 1 not checked.

## Main findings

### CONFLICT · high importance · 0:12-0:18

- Lecture: "On a timeout the congestion window drops back to one segment."
- Your notes: line 7: "timeout -> window halves"
- Suggested: line 7: "timeout -> window drops to 1 segment, back to slow start"
- Why: The notes say the window halves; the lecture says it drops to one segment.

### MISSED · high importance · 0:18-0:24

- Lecture: "Three duplicate acknowledgements trigger a fast retransmit."
- Your notes: nothing in "Loss" (lines 6-8)
- Suggested: after line 7: "3 duplicate ACKs -> fast retransmit"
- Why: The notes don't mention fast retransmit.

## Not checked

- 0:24-0:30: The receiver window caps the data in flight (the model gave no verdict)

<details><summary>Covered points (1)</summary>

- 0:06-0:12: Slow start doubles the window every round trip

</details>
