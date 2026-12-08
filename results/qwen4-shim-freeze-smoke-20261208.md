# Qwen4 shim freeze and smoke launch (owner step 3)

Authorization: results/sponsor-ruling-qwen4-retune-20261208.md and the owner's freeze/smoke instruction.

Only Qwen4 is frozen in results/setups.json: selected candidate 3 from tuning-qwen4-shim-20261208/finished.json. Native think=xhigh, num_ctx/context 65536, temperature 1.0, top_p 0.95, presence_penalty 0.0; local comparison.qwen4_shim route. Other subjects' entry bytes are unchanged. The existing tokens_per_second field is retained from the prior measurement, not remeasured by this freeze.

comparison.qwen4_smoke owns the local shim lifecycle, reusing the retune's bind/liveness/cleanup path, and invokes the existing comparison.pilot CLI in --smoke --smoke-models qwen4:35b-a3b-nvfp4 mode. Only P1/C1, seeds 1811001/1811101, unchanged shared 300,000-token backstop. No pilot/scored run, host installation, push or automatic next stage.

The wrapper retains per-cell shim request IDs and thinking totals, existing classifications, and a finished.json gate requiring two classified cells, zero test faults and nonzero native thinking in both. It stops its shim on normal exit, exceptions or SIGTERM. Completion remains unverified at launch; no polling is authorized this turn.

Prelaunch verification: 203 tests and 1577 subtests passed, 5 warnings. The new lifecycle fixture initially omitted a parent directory; fixed before this green suite.

Launch: nohup python3 -m comparison.qwen4_smoke
Evidence: /Users/sherlock/.hermes/artifacts/test-comparison/smoke-qwen4-shim-20261208/ (run/ contains the standard smoke artifacts; shim/ contains shim logs).
PID: /Users/sherlock/.hermes/artifacts/test-comparison/runner.pid
Launcher output: /Users/sherlock/.hermes/artifacts/test-comparison/smoke-qwen4-shim-20261208.log
