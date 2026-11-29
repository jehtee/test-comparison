# Sponsor ruling: step 4 tuning start (retry), 2026-11-29

Pass condition: **not met.**

- Suite green (107 tests), all committed as 6c81029: met.
- Runner alive with PID, page shows tuning running: not met. No runner launched.

Cause: test fault, not a model. `comparison/tuning.py` won't start without `--manifest`
(routes, six candidate setups, probe mappings, watchdog baselines), and nothing produces that
file. RUNNER.md says step 4 itself discovers settings and measures baselines from gate
telemetry. The code doesn't do what its own runner doc says.

No subject runs happened, so there are no model failures to rule on.

Ruling: the runner builds the manifest itself from what it discovers (`bin/hermes-runtime
--describe-options`, inferctl, the retained gate telemetry) and writes it to the artifact
directory before trial 1. Nobody writes it by hand. Two tuning-start attempts have now failed
on different defects. If a third fails, the tuning design is the question, not the next defect.
