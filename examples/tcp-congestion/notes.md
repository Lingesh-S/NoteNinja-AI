# Lecture 7: TCP congestion control

## Why congestion control
- sender too fast -> router buffers overflow -> drops -> throughput collapses (happened in the 80s)
- cwnd = congestion window = data in flight (sent, not ACKed yet) allowed by the network. EXAM!

## Terms
- MSS ~ 1460 bytes on Ethernet
- RTT = time for a segment to get there + its ACK to come back

## Slow start
- cwnd starts small: 1 segment (newer stacks use 10)
- grows quickly at the start of a connection
- ends when cwnd reaches ssthresh (slow start threshold)

## Congestion avoidance (AIMD)
- above ssthresh: +1 segment per RTT (additive increase), linear growth
- on loss: cut the window in half (multiplicative decrease)
- saw tooth graph
- AIMD -> fair share of the bottleneck

## Example from class
- ssthresh 16: 1, 2, 4, 8, 16 then 17, 18, 19, 20
- loss at 20 -> ssthresh = 10

## Detecting loss
- 2 signals: duplicate ACKs and timeouts
- ACKs are cumulative: receiver keeps asking for the missing segment
- timeout -> cwnd halves
- timer doubles after every timeout (exponential backoff)

## Fast recovery
- ssthresh = cwnd / 2, cwnd = ssthresh, stay in congestion avoidance (no slow start)

## Next week
- CUBIC, BBR
