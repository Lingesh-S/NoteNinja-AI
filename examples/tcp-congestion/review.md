# NoteNinja review: notes.md

- Lecture: `lecture.vtt` · Notes: `notes.md`
- Model: `qwen3.5:4b` (digest `d8b0f5e9760c`) · Created: 2026-12-19T12:02:59.907853+00:00

**36 teaching points:** 21 covered, 1 partial, 5 missed, 4 conflict. 6 findings dropped by checks.

## Main findings

### CONFLICT · high importance · 7:56-8:06

- Lecture: "On a timeout, ssthresh is set to half of the current window, cwnd drops back to one segment, and we go into slow start again."
- Your notes: line 29: "timeout -> cwnd halves"
- Suggested: line 29: "Change 'cwnd drops back to one segment' to 'cwnd is cut in half'."
- Why: The lecture states the window is halved on loss (which includes timeouts in this context), but the teaching point says it resets to one segment.

### CONFLICT · high importance · 8:06-8:22

- Lecture: "every year people get it wrong on the exam. A timeout does not halve the window. A timeout resets the window to one segment. Halving is the reaction to three duplicate ACKs."
- Your notes: line 29: "timeout -> cwnd halves"
- Suggested: line 29: "Change 'A timeout resets the window to one segment' to 'A timeout cuts the window in half'."
- Why: The lecture indicates the window is halved on a timeout, whereas the teaching point claims it resets to one segment.

### CONFLICT · high importance · 8:22-8:34

- Lecture: "After a timeout the sender ramps up again with slow start, doubling each round trip, until it reaches the new lower threshold, and then it switches back to additive increase."
- Your notes: line 29: "timeout -> cwnd halves"; line 30: "timer doubles after every timeout (exponential backoff)"
- Suggested: line 29: "Change 'After a timeout, the sender uses slow start...' to 'After a timeout, the sender continues in congestion avoidance...'."
- Why: The lecture says the window is halved on a timeout and uses exponential backoff, but the teaching point claims it resets to one segment and uses slow start.

### CONFLICT · high importance · 9:02-9:18

- Lecture: "Three duplicate ACKs mean a single loss in a working network, so you retransmit at once, halve the window and keep going. A timeout means the network has stalled, so the window drops to one segment and slow start begins again."
- Your notes: line 33: "ssthresh = cwnd / 2, cwnd = ssthresh, stay in congestion avoidance (no slow start)"
- Suggested: line 33: "Change 'triggers slow start' to 'continues in congestion avoidance'."
- Why: The lecture states the sender stays in congestion avoidance after three duplicate ACKs, but the teaching point claims it triggers slow start.

### MISSED · high importance · 1:11-1:31

- Lecture: "The receiver advertises rwnd in every acknowledgement it sends back. It is saying, here is how much free buffer space I have left. The receiver window caps all of this, so the sender can never have more unacknowledged data in flight than the smaller of the two windows allows."
- Your notes: nothing found
- Suggested: "Add: - Sender uses min(cwnd, rwnd) to limit unacknowledged data"
- Why: The notes do not mention that the receiver advertises rwnd in ACKs or that sender data is capped by min(cwnd, rwnd).

### MISSED · high importance · 1:31-1:44

- Lecture: "Congestion control is about cwnd. Flow control is about rwnd. Different problems, different windows."
- Your notes: nothing found
- Suggested: "Add: - Flow control uses rwnd to prevent receiver buffer overflow"
- Why: The notes do not explicitly define flow control as distinct from congestion control.

### PARTIAL · high importance · 5:26-5:46

- Lecture: "Now suppose instead that at twenty the retransmission timer had expired. Then ssthresh is still set to ten, but cwnd goes all the way down to one, and the sender goes back into slow start, one, two, four, eight, and then it switches to linear growth once it reaches ten."
- Your notes: line 24: "loss at 20 -> ssthresh = 10"
- Suggested: line 24: "Add: - Fast retransmit sets cwnd = ssthresh (no slow start)"
- Why: The note implies cwnd drops to ssthresh but misses the explicit rule that cwnd also halves (to 10) in fast retransmit.

## Worth a check

### MISSED · high importance · 0:55-1:11

- Lecture: "Now, there are actually two limits on the sender, and people mix them up all the time. The first one is the congestion window, which protects the network. The second one is the receiver window, rwnd, which protects the receiver."
- Your notes: key terms appear on line 5; check whether they cover this point
- Suggested: "Add: - rwnd = receiver window = free buffer space advertised by receiver"
- Why: The notes do not mention the receiver window (rwnd) or the second limit on the sender.

### MISSED · medium importance · 4:30-4:42

- Lecture: "If we increased multiplicatively as well, the flows would never converge. I won't prove that today, but you should know the result, which is that AIMD converges to a fair share."
- Your notes: key terms appear on line 20; check whether they cover this point
- Suggested: "Add: - Multiplicative increase alone prevents flow convergence"
- Why: The notes do not mention that purely multiplicative increase would prevent convergence.

### MISSED · high importance · 9:18-9:29

- Lecture: "And through all of this, the receiver window caps what the sender may have in flight, because the sender always uses the smaller of cwnd and rwnd."
- Your notes: key terms appear on lines 5, 12, 14, 29, 33; check whether they cover this point
- Suggested: after line 5: "Add a line: '- rwnd caps cwnd: sender uses min(cwnd, rwnd)'"
- Why: The notes do not mention the receiver window (rwnd) or its role in capping the sender's window.

<details><summary>Covered points (21)</summary>

- 1:38-1:54: The lecturer defines a TCP segment as one packet's worth of data and notes the maximum segment size is typically around 1460 bytes on Ethernet.
- 1:54-2:12: The lecturer defines round trip time (RTT) as the duration for a segment to reach the receiver and for its acknowledgement to return.
- 3:11-3:27: The lecturer describes the transition from slow start to congestion avoidance when the congestion window reaches the slow start threshold.
- 3:27-3:48: The lecturer defines congestion avoidance as a phase where the window grows linearly by adding one segment per round trip instead of doubling.
- 3:48-3:56: The lecturer introduces AIMD as the scheme combining additive increase during congestion avoidance and multiplicative decrease upon loss.
- 3:56-4:05: Multiplicative decrease happens when the sender detects a loss.
- 4:05-4:18: Plotting cwnd over time in this phase produces a saw tooth shape.
- 4:11-4:30: AIMD makes TCP fair by pushing shared flows toward equal bandwidth shares.
- 4:42-4:54: An example shows ssthresh at 16 and cwnd starting at 1 in slow start.
- 4:54-5:11: Slow start doubles the window until it hits the threshold.
- 5:11-5:26: Three duplicate ACKs trigger a fast retransmit without waiting for a timer.
- 5:46-5:57: A timeout costs more throughput than three duplicate ACKs because it restarts slow start.
- 5:57-6:13: There are two signals for loss: duplicate acknowledgements and a timeout.
- 6:13-6:24: TCP acknowledgements are cumulative and ask for the next byte waiting for.
- 7:22-7:32: Upon receiving three duplicate ACKs, the sender sets ssthresh to half the current window and cwnd to that new threshold.
- 7:32-7:37: After three duplicate ACKs, the sender does not return to slow start but continues in congestion avoidance.
- 7:37-7:46: A timeout occurs when the retransmission timer for an unacknowledged segment expires before an acknowledgement arrives.
- 7:52-7:56: A timeout reaction is stronger than three duplicate ACKs because it implies a stalled or badly overloaded network.
- 8:34-8:46: The timer value is doubled after each timeout, a process called exponential backoff.
- 8:50-9:02: TCP congestion control starts with slow start, moves to congestion avoidance at ssthresh, and handles losses via fast recovery or timeout.
- 9:29-9:36: Understanding TCP congestion control requires drawing a saw tooth diagram and explaining each drop.

</details>
