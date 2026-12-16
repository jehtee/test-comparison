# Sponsor ruling: qwen3.8-flash-next shim pilot (2026-12-16)

Artifacts: `~/.hermes/artifacts/test-comparison/pilot-flash-shim-20261216`

**Pass condition met.** All 32 cells were classified: 31 pass, 1 model failure, zero test faults. finished.json shows passed=true, context_verified=true, setups_unchanged=true, scored_started=false. Every attempt has valid shim thinking (minimum 1,735 chars), and no cell had zero thinking.

- **C11 r1 (trial-0026): model failure.** It ran to normal exit (monitor: normal_exit), with valid thinking (94,421 chars, 18 requests) and context verified. The grader ran the submitted code, which passed 25 of 26 clauses and failed C25, boundaries and seeds 1911111:0–3. This is the same kind as inkling C13 (sponsor-ruling-inkling-shim-pilot-20261215.md): wrong code, graded by script. No new kind of failure, so LESSONS.md is unchanged.

Next: the flash scored round on the shim (owner decision, second model, step 4), using the same mechanism as the inkling shim scored round.
