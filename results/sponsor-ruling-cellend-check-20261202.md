# Sponsor ruling: cell-end check (2026-12-02)

Run: cellend-check-20261202T1358 (19 cells: the 2026-11-30 pilot's repeated_noop and 100k-ceiling cells, plus gemma C1). Job: job-27.

**Pass condition met.** Every cell ended by pass-on-check (12) or the model's own end with its check failing (7). No backstop hits, no recoveries needed, no test faults. Each non-pass has its check result recorded. Injected tests for every new path passed (10/10).

| Cell | Ruling | Evidence |
|---|---|---|
| Laguna C9, C13, C16 | model failure | normal exit, 0 clauses; Laguna passed C14 with the same checker, so the check handles its code |
| KAT P10 | model failure | normal exit, plan violates ordering and resource |
| KAT C13 | model failure | 29/30 clauses |
| Qwen3.8-27B C9 | model failure | 21/22 clauses |
| Flash-Next P15 | model failure | plan violates selection |
| other 12 cells | pass | pass_on_change, incl. gemma C1 |

The six cells that sat on correct code until the old ceiling (Qwen-27B C11/C12/C14, Flash-Next C8 among them) now end as passes at once, as intended.

**Open item:** the broader test suite is not green (stale expectations from the old cell-end rules, one timing-bound flake). Fixed before the scored round launches, tests only; a runner code change would need a new smoke run.

The check counts as the smoke run (rule: one model, each family, real route): five models, both families, real route, no test faults.

**Next:** scored round, 3 runs, six local subjects at frozen setups. Controls follow once wired to the same path (runner.py still holds them as unresolved aliases). Project round length after run 1 and tell the owner if over ~48 h.
