# Inkling candidate 6 holdouts

Outcome: four holdouts passed; inkling frozen.
Ruling: results/sponsor-ruling-inkling-holdouts-20261215.md
Evidence: /Users/sherlock/.hermes/artifacts/test-comparison/tuning-inkling-shim-20261215/candidate-6-coding-redo-65536
Setup: shim; think=max; num_ctx/context_length=65536; default sampling/session; no subagents.
Only coding-small and coding-large rerun; prior planning passes retained.
Prior planning evidence: /Users/sherlock/.hermes/artifacts/test-comparison/tuning-inkling-shim-20261215/candidate-6-holdouts-65536
Tuning cells were not rerun; selection code unchanged; no pilot.

| Cell | Outcome | Shim thinking characters |
|---|---|---|
| planning-small | pass | 1080 |
| planning-large | pass | 5466 |
| coding-small | pass | 8330 |
| coding-large | pass | 12962 |

Post-run /api/ps context verified: True
Raw /api/ps: /Users/sherlock/.hermes/artifacts/test-comparison/tuning-inkling-shim-20261215/candidate-6-coding-redo-65536/ps-after.json
Inkling-only byte-preserving setups diff: /Users/sherlock/.hermes/artifacts/test-comparison/tuning-inkling-shim-20261215/candidate-6-coding-redo-65536/setups.diff
