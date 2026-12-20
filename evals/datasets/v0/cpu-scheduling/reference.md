# OS: CPU scheduling

## The question
- several processes ready -> which one gets the CPU next? the CPU scheduler decides
- the policy has a huge effect on how fast the system feels

## Process states
- running: using the CPU now
- ready: could run, waiting for its turn
- waiting (blocked): waiting for something else (disk read, key press), can't use the CPU
- scheduler only picks among ready processes
- states change many times: running -> waiting on a disk read, waiting -> ready when the data arrives

## CPU bound vs I/O bound
- CPU bound (video encoder): long compute stretches, rarely waits
- I/O bound (text editor): tiny burst, wait, tiny burst; most processes -> CPU bursts usually short
- favour I/O bound: keeps the disks and the user busy, CPU bound work fills the gaps

## Metrics (know the exact definitions!)
- turnaround = completion time - arrival time
- waiting time = total time in the ready queue
- response time = arrival until the first run (what matters for interactive programs)
- throughput = processes completed per unit of time
- CPU utilisation = fraction of time the CPU is busy
- batch system: throughput matters most; laptop: response time
- goals conflict: better response -> more switching -> less throughput; no single best scheduler

## When the scheduler runs
- running -> waiting, terminates, timer interrupt, waiting -> ready
- only the first two -> non-preemptive; also timer interrupts and arrivals -> preemptive

## FCFS
- run in arrival order until finished or blocked; non-preemptive
- simple, but convoy effect: short jobs stuck behind a long one

## Example (comes up every year)
- bursts 24, 3, 3 ms, all arrive at 0
- FCFS: waits 0, 24, 27 -> average 17 ms
- short jobs first: waits 0, 3, 6 -> average 3 ms
- same total work in both orders, only the order changed

## SJF
- pick the process with the shortest next CPU burst
- provably optimal: minimum average waiting time for a set of jobs that are all available
- next burst unknown -> predict with an exponential average: new estimate = alpha * last burst + (1 - alpha) * old estimate
- SRTF = preemptive SJF: new arrival shorter than the running process's remaining time -> preempt

## Starvation
- SJF/SRTF: a long job may never run if short jobs keep arriving
- fix: aging, the longer a process waits the more its priority is raised

## Priority scheduling
- run the highest priority ready process; lower number = higher priority (course convention)
- e.g. priority 1 runs before priority 5
- same starvation problem, same fix (aging)

## Round robin
- time quantum, typically 10-100 ms; quantum runs out -> preempt, back of the ready queue
- good response time: nobody waits more than a few quanta
- e.g. 5 processes, quantum 20 ms -> nobody waits more than 80 ms for its next turn
- example, quantum 4 ms: P1 0-4, P2 4-7, P3 7-10, P1 back until 30; waits 6, 4, 7 -> average about 5.67 ms
- worse than SJF but much better than FCFS, and no burst lengths needed
- quantum too large -> turns into FCFS
- quantum too small -> mostly switching, context switch overhead dominates
- context switch = save one process's registers, load another's; also cold caches and TLB misses
- rule of thumb: about 80% of CPU bursts shorter than the quantum

## Dispatcher
- hands the CPU to the chosen process: switch context, switch to user mode, jump to the right place
- dispatch latency = time this takes, keep it small (no useful work meanwhile)

## Multilevel feedback queue
- several ready queues with different priorities; higher queues have shorter quanta
- new processes start in the top queue
- uses its whole quantum -> probably CPU bound -> moves down a level
- gives up the CPU before the quantum ends (e.g. waits for input) -> stays where it is
- interactive processes stay at the top, long CPU bound jobs sink
- periodic boost: every process back to the top queue -> no starvation at the bottom

## Linux CFS
- completely fair scheduler: tracks CPU time per process, runs the one that has had the least (weighted by priority)
- same goals: good response, no starvation

## Next time
- scheduling on multiple cores
