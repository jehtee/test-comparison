# Sponsor ruling: Qwen4 tuning (2026-12-07)

Pass condition **met**. 24 candidate trials and 4 holdouts all ran and were classified. Candidate 4 is selected (no thinking, temperature 0.7, top_p 0.8, presence_penalty 1.5, 65,536 context) at 73.2 tok/s. The holdout is inconclusive. `results/setups.json` and the other subjects are unchanged.

- **The 7 planning-large failures (6 search, 1 holdout) are model failures.** Each is `normal_exit` at 324–522 tokens, with a well-formed plan.json that failed the check. Other subjects passed this cell on the same checker. This applies sponsor-ruling-tuning-inactivity-20261129.md and sponsor-ruling-tuning-complete-20261130.md.
- **The other failure, candidate 3 coding-large, is a model failure** on the same evidence: `normal_exit` at 642 tokens, then the check failed.
- **The inconclusive holdout doesn't void the setup** (sponsor-ruling-retune-20261130.md). Freeze candidate 4.
- **The "unexpected tracked changes" to comparison/page.py are not a tuning fault.** They come from the concurrent page job (job-page5), not from the tuning run.
- **The 100k trial ceiling is correct for tuning** (DESIGN §4), and the most any trial used was about 3k. Smoke and scoring keep the shared 300k backstop.
- **grading-summary.json records pass/fail but no failing check**, so a reader can't see why a plan failed. This is the same gap as the open report-reason lesson, and it gets fixed with it before scoring.
