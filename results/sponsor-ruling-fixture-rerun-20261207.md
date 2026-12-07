# Sponsor ruling: 10-cell fixture-fault rerun (2026-12-07)

Job: rerun the 10 `test_fault_rerun` coding cells of scored-20261202T1858 (ruling: sponsor-ruling-fixture-regrade-20261207.md). Report: results/rerun-fixtures-20261207.md.

Pass condition **met**: all 10 cells ended as pass or model failure with evidence; no test faults; unselected cells unchanged (SHA-256 verified).

- 8 passes (Qwen3.8-27B C10:1; gemma C6:2, C6:3, C8:1, C8:2, C9:3, C10:1, C10:3): stand.
- gemma C6:1 (trial-0001): **model failure.** Only `boundaries` case 21 fails: `reserve('a','v',1, expected={})` returned 9 instead of raising. Contract C16: expected is None or an *exact* affected-resource version mapping; `{}` omits `a`.
- gemma C10:2 (trial-0006): **model failure.** Every snapshot omits `clock`; CONTRACT.md line 68 declares `clock` in the snapshot schema.
- Report defect (no score effect): the rerun report's reason column says "hidden checks passed" for both model failures. The reason must name the failed tests. Fix in `comparison/runner.py`'s report writer before Qwen4's scored run; LESSONS line added.

Next: Qwen4 entry gate (speed check), per the owner's decision (sponsor-ruling-owner-qwen4-20261207.md).
