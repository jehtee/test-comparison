# Sponsor ruling: tuning, stall on trial 2 (2026-11-29)

Previous job (tuning start): **met.** Suite green, committed, manifest passes for six subjects, runner started, tuning ran.

Runs in `tuning-20261129-metadata-retry1`:

- Laguna, planning-small, cand 0: **pass**.
- Laguna, planning-large, cand 0: **test fault.** It was flagged "inactivity" 0.55 s after a progress sample showing tool phase. The calibrated `tool` window is 0.022 s, built from tool durations of 1–5 ms × margin 4. Progress is sampled about every 1.14 s, so any tool phase that lasts across one sample trips the watchdog. The worker log is empty, so nothing points to the model. The watchdog window is shorter than its own sampling interval. That is the defect, and the run doesn't count against Laguna.

Fix: every phase window must be at least a few progress-sampling intervals, so a stall is only declared when progress has really stopped (criterion 9). Then redo the run from the fixed start state.
