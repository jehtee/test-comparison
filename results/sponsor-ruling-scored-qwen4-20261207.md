# Sponsor ruling: Qwen4 scored cells (scored-qwen4-20261207T130652)

The pass condition is **met for the cells**. It is **open for the page**.

- 96 cells: 70 pass and 26 model failures. 0 test faults. Counted by script from the run's `provisional` journal records.
- Every trial directory keeps its classification, worker result, events and grading summary. Every failure names its failing check.
- **Planning, 23 failures: model failures.** 19 of them include `trace`. LESSONS line 13 already describes this: a model drops a selected job from a requirement entry. The rest fail `eligibility`, `selection` or `resource`. All of these checks passed their reference and failed their broken solution (criterion 4). The same checks pass for other cells at the same levels.
- **Coding, 3 failures: model failures.** C2:3 and C5:1 fail `C01`. C7:2 fails `C01`, `C04` and `boundaries`. Qwen4 passes C2 and C5 in its other replicates under the same check. The C2:3 and C5:1 outputs are identical (`C01` case 1 returns -1 where the reference rejects it). That is the model's own code, not the fixture. Lesson 52's positional-call fault doesn't apply: these calls succeed.
- No new kind of failure, so LESSONS.md is unchanged.
- **Open:** the Qwen4 results aren't in git yet, and the merged page hasn't been checked since the run completed. That is the next job. The findings follow after it.
