# Inkling shim smoke launch (2026-12-15)

Authorized by results/sponsor-ruling-inkling-coding-redo-20261215.md.

Reuses comparison.qwen4_smoke and its shared local shim lifecycle, parameterized by model. Invokes existing comparison.pilot --smoke --smoke-models inkling-2-mini only. P1/C1, seeds 1811001/1811101, shared 300,000-token backstop. Frozen route: localhost port 18084, think=max, num_ctx/context_length 65536. No pilot, host installation, push, or automatic next stage.

| Cell | Outcome | Classification | Thinking chars | Evidence |
|---|---|---|---:|---|
| P1 | pending | pending | pending | /Users/sherlock/.hermes/artifacts/test-comparison/smoke-inkling-shim-20261215/run/trial-0000 |
| C1 | pending | pending | pending | /Users/sherlock/.hermes/artifacts/test-comparison/smoke-inkling-shim-20261215/run/trial-0001 |

The runner replaces this pending table on exit with retained classifications and per-cell thinking-character totals. finished.json requires two classified cells, no test faults, nonzero thinking in both, and byte-identical results/setups.json. Shim liveness and cleanup evidence are retained under shim/ and shim-stopped.json.

Launch: nohup python3 -m comparison.qwen4_smoke --model inkling-2-mini
PID: /Users/sherlock/.hermes/artifacts/test-comparison/runner.pid
Log: /Users/sherlock/.hermes/artifacts/test-comparison/smoke-inkling-shim-20261215.log

Verification: full suite had 221 passing tests and 1582 passing subtests; its only failure was a stale inkling tuning_run_id fixture (known LESSONS.md case), updated to the reviewed freeze. The corrected fixture and both model smoke lifecycle/report tests then passed (3 tests). An intervening broader targeted run hit the terminal's 180-second timeout; no model smoke was launched by that check. results/setups.json has no diff.

Completion remains unverified at launch; no polling authorized.
