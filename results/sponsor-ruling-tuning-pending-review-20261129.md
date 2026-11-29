# Sponsor ruling — step 4 tuning, pending-review stop (2026-11-29)

Run: `tuning-20261129T025615-monitor-contract`.

## Previous job's pass condition

Met. Suite green, diff limited to the contract, committed (ff936d7), runner launched, site-state showed tuning running. The contract fix works: Laguna went past `search-0-coding-large:1` (model_failure) and on to trial 6.

## Halting trial

`subject-0/search-1-planning-large:1` (Laguna, candidate setup 1): **model failure, counts. Don't rerun it.**

Evidence: the worker exited normally (`completed`). The second sample ended with `finish=length` at 6421 tokens, for 6460 in total. That equals the generation allowance (6460 = 4 × the model's own completed planning-large usage). The model used four times what it needed under its other setup and still produced no result. That's this setup failing, not the test.

The halt message prints the monitor result (`outcome: pass`), not the classification (`model_failure`, `pending_review: true`). It looks like the contract bug again, but it isn't. The stop was designed behaviour for pending_review.

## Test change required

Stopping the whole tuning run on every pending_review stalls the round, and each relaunch costs a builder turn (criterion 9). Change the lever: pending_review records a provisional model_failure, flags it in site-state, and tuning continues. The sponsor rules on all flagged trials in one batch when tuning ends. A trial the sponsor overturns is rerun then. test_fault still stops.
