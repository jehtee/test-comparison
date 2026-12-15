# Sponsor ruling: inkling candidate 6 coding redo (2026-12-15)

Job: fix the TMPDIR test fault in shared code (230a992), rerun inkling candidate 6's coding holdouts, freeze if they pass.

- Pass condition met. coding-small and coding-large both pass, with 8330 and 12962 shim thinking chars. No test faults. The planning passes stand (1080 and 5466 chars).
- Frozen (cb66810): the setups.json diff touches only inkling-2-mini. It now uses the shim route, think=max and num_ctx/context_length 65536, with default sampling, default session and no subagents. Post-run /api/ps context was verified.
- The TMPDIR fix (results/sponsor-ruling-inkling-holdouts-20261215.md) held on the rerun. No new kind of failure, so LESSONS.md is unchanged.

Next (owner decision, step 3 gate): an inkling-only smoke through the shim. The pilot follows only if the smoke has zero test faults.
