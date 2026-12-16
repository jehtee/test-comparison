# Sponsor ruling: flash shim smoke retry, 2026-12-16

Job: pin the frozen num_ctx in the shared load gate (fcb7555), then rerun the flash shim smoke. Artifacts: ~/.hermes/artifacts/test-comparison/smoke-flash-shim-20261216b.

**Pass condition met.**
- ps-loaded.json shows context_length 87772 in both cells. The end-of-run /api/ps (shim/ps-3-smoke.json) does too.
- P1 pass, C1 pass. No test faults, no model failures.
- Shim thinking chars: P1 1,768 (2 requests), C1 13,761 (4 requests). Both valid.
- finished.json: passed true, pilot_started false, setups_unchanged true, context_verified true.

The test fault from sponsor-ruling-flash-shim-smoke-20261216.md is fixed in shared code (comparison/pilot.py load gate). LESSONS.md already covers it. No new kind of failure.

Next: the flash-only shim pilot (owner decision, second model, step 3), using the same mechanism as the inkling shim pilot.
