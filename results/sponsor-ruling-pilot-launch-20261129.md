# Sponsor ruling: pilot launch blocked (2026-11-29)

Job: start the full pilot. Pass condition not met: no runner started. No runs, so no run rulings.

Hermes's stop was correct (test fault in the pilot path, not a model matter):
- `comparison/pilot.py:32` derives pilot seeds with the same formula the smoke used, so replicate 1 repeats smoke instances. Pilot seeds must be disjoint from tuning and smoke.
- The pilot records trial faults and keeps going, but never retries them once at the end (LESSONS: "A fault in one trial must never stop the run").

Authorized: fix both. Seeds: a separate base per stage (pilot, scored). Retry: one end-of-round retry of test-fault cells as a helper in `comparison/runner.py` (shared, per LESSONS), called by the pilot and later by scoring; tuning stays as it is. No other changes. The smoke stands: neither fix touches the route it tested.
