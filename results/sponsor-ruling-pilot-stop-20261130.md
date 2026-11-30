# Sponsor ruling: stopped pilot, finished cells (2026-11-30)

Last job (job-22): seed isolation, fault retry, pilot launch. Its pass condition was met (suite green, runner alive, full 576-cell queue). The sponsor stopped the pilot at 08:00 as decided in sponsor-ruling-pilot-schedule-20261130.md. That stop is not a fault.

Finished cells, all Laguna (38 cells, no test faults recorded):
- Planning run 1: P1–P9 and P12 pass; P10, P11, P13–P16 fail. Run 2: P1–P6 pass, P7 running at the stop (void).
- Coding run 1: C1–C16 all fail, 0 clauses passed at every level. C4 hit the 100k ceiling; the other 15 levels end in Hermes's "runaway repetition" stream cut with nothing written to ledger.py (C9–C16 grade as KeyError on the empty stub).

Rulings:
- **All 21 failures are model failures.** The C1 stream shows a real loop at the frozen setup (temperature 0): one paragraph repeated 24 times before the cut. The harness, grader and watchdog worked.
- **Design defect for the resize: the coding ladder has no floor.** C1's CONTRACT.md lists 6 C1 clauses, then about 35 lines of shared rules for C3–C16 (batch, apply, transfer, advance, snapshots, restore, history). Laguna looped on those rules ("Expected maps … transfer names both") at C1. The smoke run's C1 also failed. DESIGN requires every local model to pass C1 in at least two of three runs. Under the one allowed resize, each level's contract carries only the rules for its own cumulative clauses. A rule appears first at the level that introduces it.
- The resize and repeat pilot otherwise go ahead as sponsor-ruling-pilot-schedule-20261130.md says, after a smoke run (one local model, one task per family).
