# Sponsor ruling: Sonnet broker fix and rerun (2026-12-07)

Job: rename the MCP server, end the cell as a test fault on an invalid init, probe, and rerun Sonnet P1:1 and C1:1. **Pass condition met** (f38d7d5):

- Suite: 175 passed. The probe's init event lists mcp__bench__bench_read, bench_write and bench_run, with no server errors.
- Sonnet P1:1: pass, 553 tok, 12.4 s. Sonnet C1:1: pass, 1464 tok, 18.2 s. 0 test faults. Both init events list the broker tools.
- The Terra cells from the earlier smoke stand (both pass).

No new failure kind. The reserved-name fault is already in LESSONS.md.

## Next

The controls smoke had no test faults, so the full controls round can start. Sonnet and Terra run at default setup on every scored task, level and seed, 3 replicates each.
