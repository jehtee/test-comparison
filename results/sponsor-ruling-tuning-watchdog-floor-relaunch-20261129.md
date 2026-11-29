# Sponsor ruling: tuning relaunch after watchdog floor (2026-11-29)

Previous job (static floor + relaunch): **met.** Suite green (111), the runner diff is only the floor, 4c771d8 is committed, and the runner was started and was running tuning in `tuning-20261129T023140-watchdog-floor`.

Runs:

- Laguna, planning-small and planning-large: done (2/28). No fault.
- Laguna, coding-small cand 0 (`search-0-coding-small:1`): **test fault.** The tool call started at t=194.0 (journal seq 184–187: `phase: tool`, counters frozen, a tool in flight). It was flagged `inactivity` at t=198.0, about 4 s later. The floor is `3 * poll` ≈ 3.4 s, which is shorter than an ordinary tool call such as running a test suite. Nothing points to the model, and the run doesn't count against Laguna.

This is the third fault from the watchdog's window length (calibrated window, then the static floor, now this). Per the guardrails, the lever changes: no further window sizing. A stall must mean that the worker has really stopped making progress. Progress means a counter change **or** growth in the worker's process-tree CPU time or log output. A clock alone never decides it.
