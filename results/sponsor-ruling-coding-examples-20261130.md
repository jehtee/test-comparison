# Sponsor ruling: coding examples leak later levels (2026-11-30)

Repeat pilot, Laguna, C1–C12: every cell has the same pattern. Laguna reads CONTRACT.md and test_public.py, then reasons for 29k–100k tokens without writing code, and Hermes's repetition guard cuts the stream, so ledger.py stays a stub.

The resize scoped CONTRACT.md to each level (C1 is now 6 clauses, 1.2 KB). But test_public.py at C1 still contains the examples for every level, gated by `if level >= 3 … >= 10` (batch, cancel, snapshot, restore, transfer). Laguna's C1 reasoning ends on how `transfer` and `cancel` should work, features C1 doesn't have. The examples file still shows the whole ladder, which repeats the leak the resize meant to remove. That part of the earlier ruling wasn't carried through.

Ruling:
- **Test fault, partly.** The material at each level must contain only that level's operations. test_public.py is scoped per level the same way CONTRACT.md is. That completes the existing ruling (sponsor-ruling-pilot-stop-20261130.md) and is not a second resize.
- The repeat pilot keeps running: every model sees the same material, and its data still calibrates the levels and the schedule. Laguna's pilot coding cells are recorded with this caveat, not as clean model failures.
- Before the scored round, Hermes scopes test_public.py, checks every level's reference and broken solutions against it, and runs the smoke run (Laguna C1 and one other model's C1) on the scoped material. If Laguna still loops on scoped C1, that is a model failure.
