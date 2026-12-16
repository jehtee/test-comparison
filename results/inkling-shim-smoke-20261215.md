# Inkling shim smoke (2026-12-15)

Existing comparison.pilot --smoke --smoke-models inkling-2-mini; P1/C1, seeds 1811001/1811101, shared 300,000-token backstop.
Frozen local shim: port 18084, think=max, num_ctx=65536. No pilot.

| Cell | Outcome | Classification | Thinking chars | Evidence |
|---|---|---|---:|---|
| P1 | pass | pass | 1553 | /Users/sherlock/.hermes/artifacts/test-comparison/smoke-inkling-shim-20261215/run/trial-0000 |
| C1 | pass | pass | 11403 | /Users/sherlock/.hermes/artifacts/test-comparison/smoke-inkling-shim-20261215/run/trial-0001 |

Setups unchanged: True.
Shim evidence: /Users/sherlock/.hermes/artifacts/test-comparison/smoke-inkling-shim-20261215/shim/shim-3-smoke.jsonl
Gate evidence: /Users/sherlock/.hermes/artifacts/test-comparison/smoke-inkling-shim-20261215/finished.json
