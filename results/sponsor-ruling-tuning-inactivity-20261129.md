# Sponsor ruling: tuning, inactivity kills (2026-11-29)

Run: `tuning-20261129T030918-pending-review`. Previous job (pending_review continues, commit 340405f, relaunch): pass condition met.

## Rulings

- **Every `reason: inactivity` trial is a test fault** (Laguna 9, KAT 13 in pending_review, plus any not listed). Evidence: watchdog_calibration for Laguna search-1-coding-small:1 sets `windows.tool = 3` s from millisecond baselines; the trial was killed ~4 s into a tool call (journal seq 97→101) while the tool was running. `generated_tokens` reads 0 throughout decode, so decode progress is not seen either. They don't count. They get rerun.
- **`reason: normal_exit` failures stand as model failures** (Laguna planning-large search-2..5 and holdout-0). The model ended its run and the check failed. These are consistent with the earlier planning-large ruling.
- **The frozen Laguna setup and the KAT search results are void.** They were chosen on data with test faults in it.
- **KAT holdout-0-planning-small**, which raised "TestFault: unseen holdout failed", is void with the rest. A design that halts all tuning when one model's holdout fails breaks criterion 9. That is the next change after this one, not part of it.

## Lever change

This is the fourth loop on the per-phase calibrated windows (floor, floor, progress definition, contract). Per the Swirl guardrail, the calibrated-window mechanism is dropped, not tuned again. Next: stall = no change in direct liveness signals (engine tokens, worker log growth, tool process CPU, workspace writes) over one fixed no-progress window.
