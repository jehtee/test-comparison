# Sponsor ruling: resize and smoke (2026-11-30)

Last job (job-23): one ladder resize, scoped coding contracts, Laguna smoke. **Pass condition met.** The suite is green with the new C1/C2 contract test, every level's reference/broken checks pass, the projection is 38.85 h (≤ 40 h, results/ladder-resize-20261130.md), and the smoke runner ran to its end.

Smoke cells (Laguna, fresh smoke seeds, real route):
- P1: pass.
- C1: **model failure.** The C1 CONTRACT.md is now scoped: 6 clauses, no later operations. Laguna read it and test_public.py, then streamed about 30k tokens (128k chars) of reasoning in one request. It went round and round on which error to raise first, then Hermes's repetition guard cut the stream, so ledger.py stayed a stub (0/6 clauses). The watchdog, grader and evidence all worked. This is the same kind of failure as in sponsor-ruling-pilot-stop-20261130.md, and that ruling applies.

No test faults, so the repeat pilot starts as sponsor-ruling-pilot-schedule-20261130.md specifies: one run, 192 cells, pilot seed base. Its pass conditions are unchanged and will not be moved after the data arrives. Laguna has now failed C1 three times at its frozen setup, so "level 1 passed by every model" may fail on Laguna alone. If it does, the pilot ruling goes to the owner as already decided, and the C1 data from the other models is the evidence for that decision.
