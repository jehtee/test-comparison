# Sponsor ruling: tuning stop on missing usage (2026-11-29)

Last job (fixed 100k ceiling, relaunch): pass condition met at launch — suite green, committed (925856f), runner started, 26 reruns.

Runner then stopped at Laguna `holdout-3-coding-small:1`: `TestFault: completed tuning lacks aggregate completion usage` (comparison/tuning.py:407), and paused the whole route.

Rulings:
- That trial: **test fault**. A sample without a `completion_tokens` field is the harness's accounting, not the model's behaviour. Rerun it.
- The check itself is a remnant of the deleted usage-derived allowance; with a fixed ceiling enforced while streaming, a completed trial needs no aggregate usage. Missing usage falls back to the live streamed count.
- Halting the round on one trial's fault breaks criterion 9. This is the third job on halting (job-15, job-liveness), so the mechanism is now fixed by the sponsor: a test fault on a trial is recorded and the runner moves on; test-faulted trials are retried once at the end of the run; nothing pauses the route.
- All other recorded model_failure trials stand as recorded (ceiling hits were already ruled in sponsor-ruling-tuning-ceiling-20261129.md).
