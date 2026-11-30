# Sponsor ruling: step 4 tuning, generation ceiling (2026-11-29)

Run: `tuning-20261129T202824-fixed-liveness`.

## Previous job's pass condition

Met. The calibration code is gone, the suite is green (116 tests), a1852fa is committed, and the runner ran to the end. Tuning now reads "provisional complete": 6 models × 28 trials, with 25 trials flagged pending_review.

## Flagged trials: all 25 are test faults

Each of the 25 flagged trials has the same evidence. One request ends `finish=length`, and then `worker.log` shows `aggregate tuning generation ceiling` three times before Hermes gives up. The allowance in every case is "own completed tuning usage x4", and it is small: 1,040 to 1,896 tokens for Qwen3.8-27B (thinking on), 1,096 to 1,236 for gemma, and 1,260 for KAT on coding-small. The failures cluster in planning-large, and every candidate except the cheapest one fails there, holdouts included.

The cap is set at four times the model's cheapest completion, so it removes any setup that costs more than that one. That includes thinking-on setups, and it pushes the selection toward whatever setup is cheapest, not best (criterion 5). These runs were cut off, so they measure the cap, not the model. They are test faults. That also overturns the earlier ruling that Laguna `search-1-planning-large:1` was a model failure. It had the same cause, and that ruling is superseded.

The three `repeated_noop` stops were the model repeating the same no-op call. They are model failures and stand.

## Change required (new lever: drop the usage-derived allowance)

Two earlier jobs reworked how ceiling hits are reported (result shape, pending_review). Neither fixed the allowance itself. Replace it with one fixed ceiling per trial: 100,000 completion tokens, the same for every model and cell, with thinking counted. That is more than 3× the largest allowance ever set. A hit is a model failure (a runaway), not a pending review. Delete the x4 and bootstrap allowance code and the review-on-hit path. Replace the matching DESIGN.md text.
