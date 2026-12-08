# Sponsor ruling: Qwen4 shim pilot (owner step 3) — 2026-12-08

Run: `pilot-qwen4-shim-20261208` (launch report `qwen4-shim-pilot-launch-20261208.md`).

**Pass condition met.** Before launch: 32 Qwen4-only cells, seeds and backstop matching the pilot allocation, frozen candidate 3. After the run: all 32 cells classified, 28 pass, 4 model failures, **0 test faults**, no zero-thinking cells (fewest thinking characters: 6,737).

Failures:
- **P13, P16: model failure.** Check violation `trace` alone. Covered by LESSONS "Planning failures at P7+ are mostly the trace table".
- **C13: model failure (runaway).** Backstop at 300k tokens in decode, ~1.1M thinking chars over 13 requests. The last actions re-read CONTRACT/test_public/ledger.py, and ledger.py is unchanged from the start (`_missing` sites intact). Its graded submission raises KeyError. It also tried to read Hermes's pruned-output cache by absolute path (rejected). Not causal: it re-read the source files. New LESSONS line.
- **C15: model failure (runaway).** Backstop at 300k, ~1.1M thinking chars over 21 requests. Its graded submission fails C01 (negative balance). Per the 2026-12-02 owner ruling, a backstop hit with runaway evidence is a model failure.

Next: owner step 4. Run Qwen4's scored cells, 3 replicates, at the frozen shim setup, with the same seeds and checks as the scored round. The shim smoke already met the smoke gate.
