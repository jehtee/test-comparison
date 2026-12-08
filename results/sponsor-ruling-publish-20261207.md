# Sponsor ruling: final round published (84fcda5)

Job: publish scored-20261202T1858 with Qwen4's 96 graded cells merged.

**Pass condition met.**
- Qwen4 is on the page and in `results/round-summary-scored-20261202T1858.md` beside the other eight local models; the other models' 1,221 baseline files are SHA-256 unchanged (Hermes's report).
- The summary names its script (`comparison/publish_round.py`) and takes every number from `round-data-scored-20261202T1858.json`.
- Suite green: 196 tests, 1,577 subtests.

No runs were made, so no failures to classify.

**Test fault (page, not scores):** the page shows Qwen4's size as "?" because `model_sizes` in site-state was never filled for it (owner report, 2026-12-07). No score is affected. Fix: fill sizes for every subject from `inferctl models` and re-render; a data fix, no code change. LESSONS.md line added.

Next: that fix, then the sponsor writes FINDINGS.md.
