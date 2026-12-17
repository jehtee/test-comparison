# Sponsor ruling: flash scored run through the shim (2026-12-16)

Run: `scored-flash-shim-20261216`, 96 qwen3.8-flash-next:125b-mlx cells, frozen shim setup (xhigh, num_ctx 87772), same seeds/checks/300k backstop as scored-20261202T1858. Launch: results/flash-shim-scored-launch-20261216.md.

**Pass condition met.** All 96 cells classified: 87 pass, 9 model failures, 0 test faults. `finished.json`: passed=true, every attempt valid and context_verified, zero-thinking cells: none, setups_unchanged=true.

## Failed cells

| Cell | Result | Ruling | Covered by |
|---|---|---|---|
| P9 r2 | failed ordering, selection, `trace` | model failure | LESSONS: planning failures are the trace table |
| C1 r2 | hidden checks C01/C04/C05, boundaries, seeds | model failure | sponsor-ruling-flash-shim-pilot-20261216.md (wrong code, graded by script) |
| C11 r2, C11 r3 | hidden checks C25, boundaries, seeds | model failure | same |
| C13 r2, C14 r2, C12 r3, C14 r3 | hidden checks C25, C28, boundaries, seeds | model failure | same |
| C16 r3 | hidden checks C25, C28, C33, boundaries, seeds | model failure | same |

All ran to a graded submission; the checks pass the reference (criterion 4). No new kind of failure; LESSONS.md unchanged.

Both retuned models are done. Next, per the owner's note: script-counted summary and page for the three shim runs (Qwen4, inkling, flash), then FINDINGS.md.
