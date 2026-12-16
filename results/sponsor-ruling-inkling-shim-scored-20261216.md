# Sponsor ruling: inkling scored run through the shim (2026-12-16)

Run: `scored-inkling-shim-20261215`, 96 inkling-2-mini cells, frozen shim setup, same seeds/checks/300k backstop as scored-20261202T1858. Launch: results/inkling-shim-scored-launch-20261215.md.

**Pass condition met.** All 96 cells classified: 84 pass, 12 model failures, 0 test faults. `finished.json`: passed=true under the fixed gate, every attempt valid, zero-thinking cells: none, setups_unchanged=true.

## Failed cells

| Cell | Result | Ruling | Covered by |
|---|---|---|---|
| P13 r1, P16 r1, P16 r3 | failed `trace` | model failure | LESSONS: planning failures are the trace table |
| C14 r1, C14 r2, C16 r1 | submission raises KeyError (ledger incomplete) | model failure | sponsor-ruling-qwen4-shim-pilot-20261208.md, sponsor-ruling-inkling-shim-pilot-20261215.md |
| C11 r1, C11 r2, C13 r3, C15 r1, C15 r2, C16 r2 | hidden checks: wrong outcomes | model failure | validated checks (criterion 4); the reference passes the same check |

No new kind of failure; LESSONS.md unchanged.

Next, per the owner's note: qwen3.8-flash-next:125b-mlx, step 1, route through the existing shim.
