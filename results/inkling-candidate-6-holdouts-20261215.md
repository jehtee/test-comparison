# Inkling candidate 6 holdouts

Outcome: not frozen: Holdout, thinking engagement, or api/ps context verification failed; not frozen
Ruling: results/sponsor-ruling-inkling-retune-20261215.md
Evidence: /Users/sherlock/.hermes/artifacts/test-comparison/tuning-inkling-shim-20261215/candidate-6-holdouts-65536
Setup: shim; think=max; num_ctx/context_length=65536; default sampling/session; no subagents.
Tuning cells were not rerun; selection code unchanged; no pilot.

| Cell | Outcome | Shim thinking characters |
|---|---|---|
| planning-small | pass | 1080 |
| planning-large | pass | 5466 |
| coding-small | test_fault | 5427 |
| coding-large | test_fault | 11086 |

Post-run /api/ps context verified: True
Raw /api/ps: /Users/sherlock/.hermes/artifacts/test-comparison/tuning-inkling-shim-20261215/candidate-6-holdouts-65536/ps-after.json
results/setups.json unchanged.
