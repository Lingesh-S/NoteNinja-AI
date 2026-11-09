# NoteNinja review: notes.md

- Lecture: `lecture.vtt` · Notes: `notes.md`
- Model: `qwen3.5:4b` (digest `d8b0f5e9760c`) · Created: 2026-11-09T15:29:52.659719+00:00

**38 teaching points:** 13 covered, 1 partial, 5 missed, 1 conflict. 17 findings dropped by checks. 1 not checked.

## Main findings

### CONFLICT · high importance · 7:56-8:06

- Lecture: "On a timeout, ssthresh is set to half of the current window, cwnd drops back to one segment, and we go into slow start again."
- Your notes: line 29: "timeout -> cwnd halves"; line 30: "timer doubles after every timeout (exponential backoff)"
- Suggested: line 29: "On a timeout: cwnd drops to 1 segment (not halved)."
- Why: The notes state that on a timeout, the window is cut in half, which contradicts the lecture stating it resets to one segment.

### MISSED · high importance · 1:11-1:31

- Lecture: "The receiver advertises rwnd in every acknowledgement it sends back. It is saying, here is how much free buffer space I have left. The receiver window caps all of this, so the sender can never have more unacknowledged data in flight than the smaller of the two windows allows."
- Your notes: nothing found
- Suggested: "Add: Receiver advertises rwnd in every ACK; sender uses min(cwnd, rwnd)."
- Why: The notes do not mention that the receiver advertises rwnd in ACKs to cap unacknowledged data.

### MISSED · high importance · 1:31-1:44

- Lecture: "Congestion control is about cwnd. Flow control is about rwnd. Different problems, different windows."
- Your notes: nothing found
- Suggested: "Add: Flow control is managed by rwnd; it's a different problem than congestion control."
- Why: The notes do not explicitly define flow control as distinct from congestion control.

### PARTIAL · high importance · 5:26-5:46

- Lecture: "Now suppose instead that at twenty the retransmission timer had expired. Then ssthresh is still set to ten, but cwnd goes all the way down to one, and the sender goes back into slow start, one, two, four, eight, and then it switches to linear growth once it reaches ten."
- Your notes: line 24: "loss at 20 -> ssthresh = 10"
- Suggested: line 24: "Add: cwnd also drops to 10, then continues linear growth."
- Why: The notes show the drop to 10 but miss the critical detail that cwnd also resets to 10 (not just ssthresh).

## Worth a check

### MISSED · high importance · 0:55-1:11

- Lecture: "Now, there are actually two limits on the sender, and people mix them up all the time. The first one is the congestion window, which protects the network. The second one is the receiver window, rwnd, which protects the receiver."
- Your notes: key terms appear on line 5; check whether they cover this point
- Suggested: "Add: There are two limits: cwnd protects the network, rwnd protects the receiver."
- Why: The notes do not mention the receiver window (rwnd) or the two limits on the sender.

### MISSED · medium importance · 4:30-4:42

- Lecture: "If we increased multiplicatively as well, the flows would never converge. I won't prove that today, but you should know the result, which is that AIMD converges to a fair share."
- Your notes: key terms appear on line 20; check whether they cover this point
- Suggested: "Add: Without AIMD, flows would never converge if they increased multiplicatively."
- Why: The notes do not mention the theoretical consequence of multiplicative-only growth (non-convergence).

### MISSED · high importance · 5:46-5:57

- Lecture: "So the same loss costs a lot more throughput when it shows up as a timeout. That is the whole reason fast retransmit exists."
- Your notes: key terms appear on lines 4, 27, 29, 30; check whether they cover this point
- Suggested: "Add: A timeout restarts slow start (cwnd=1), costing more throughput than 3 dup ACKs."
- Why: The notes do not compare the throughput cost of a timeout versus duplicate ACKs.

## Not checked

- 7:07-7:22: Duplicate ACKs indicate data is flowing and the network is congested but not broken. (the model gave no verdict)

<details><summary>Covered points (13)</summary>

- 1:38-1:54: The lecturer defines a TCP segment as one packet's worth of data and notes the typical maximum segment size on Ethernet.
- 1:54-2:12: The lecturer defines round trip time (RTT) as the duration for a segment to reach the receiver and its acknowledgement to return.
- 2:12-2:40: The lecturer explains slow start as the initial phase where the congestion window doubles every round trip until a loss or threshold is reached.
- 2:40-3:04: The lecturer describes how slow start doubles the congestion window per round trip, noting it is technically exponential growth.
- 3:11-3:21: The lecturer identifies two conditions that end slow start: packet loss or reaching the slow start threshold.
- 3:21-3:38: The lecturer introduces congestion avoidance as the second phase where the sender probes carefully near path capacity.
- 3:38-3:48: The lecturer explains that in congestion avoidance, the sender adds one segment per round trip rather than per acknowledgement.
- 3:48-3:56: The lecturer defines AIMD as the scheme combining additive increase and multiplicative decrease.
- 3:56-4:05: Multiplicative decrease happens when the sender detects a loss.
- 4:11-4:30: AIMD makes TCP fair by pushing shared flows toward equal bandwidth shares.
- 4:42-4:54: An example shows ssthresh at 16 and cwnd starting at 1 during slow start.
- 4:54-5:11: Slow start doubles the window until it hits the threshold.
- 5:11-5:26: Three duplicate ACKs trigger a fast retransmit without waiting for a timer.

</details>
