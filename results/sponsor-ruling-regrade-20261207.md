# Sponsor ruling: message-insensitive check and regrade (2026-12-07)

Job: fix the coding check's message comparison, then regrade scored-20261202T1858 from stored outcomes. **Pass condition met** (d10e866):

- Suite: 161 passed. Criterion 4: C1–C16 references pass, all 336 mutants rejected.
- Exactly 3 cells flip to pass (gemma C1:1, C1:2; flash-next C1:2). No other status changed. Originals kept as classification.orig.json.
- Coding totals: gemma [5,5,6], flash-next [14,13,13], others unchanged. The page shows them.
- Round totals: 405 pass, 171 model_failure, 0 test_fault.

No new failures. The fault is already in LESSONS.md ("A check grades only what the contract states").

## Next

Controls (Sonnet, Terra) at default setup on the same inputs and checks. Smoke run first (P1 and C1 per control, real route).
