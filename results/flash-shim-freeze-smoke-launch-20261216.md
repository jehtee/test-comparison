# Flash shim freeze and smoke launch (2026-12-16)

Owner steps 2–3, authorized by results/sponsor-ruling-flash-shim-retune-20261216.md.

Frozen flash alone in results/setups.json to tuning-flash-shim-20261216 candidate 5: local comparison.qwen4_shim route, think=xhigh, num_ctx=87772, exact selected sampling. Evidence: /Users/sherlock/.hermes/artifacts/test-comparison/tuning-flash-shim-20261216/finished.json and its four holdouts. All bytes outside the flash entry verified unchanged.

Extended the existing comparison.qwen4_smoke model selector to flash; no new launcher or shim. It invokes comparison.pilot --smoke --smoke-models qwen3.8-flash-next:125b-mlx, using the existing P1/C1 cells, seeds 1811001/1811101 and shared 300,000-token backstop. The existing cold-unload shim lifecycle is unchanged. The smoke now retains /api/ps readback in shim/ps-3-smoke.json and rejects a context mismatch using the shared model-aware verifier.

Completion gate: two classified cells, each pass or model_failure, no test faults, nonzero thinking in both cells, unchanged frozen setups, verified resident context, and finished.json pilot_started=false. No pilot or automatic next stage.

Verification: full suite returned 236 passed, 1582 subtests passed and one stale reviewed-setups fixture failure caused by this freeze. Updated that fixture; the fixture and all three model smoke lifecycle tests then passed (4 tests). Five existing collection warnings. git diff --check passed; port 18084 was free before launch.

Launch from repository root:

    nohup env TMPDIR=/Users/sherlock/.hermes/cache/scratch PYTHONPATH="$PWD" python3 -u -m comparison.qwen4_smoke --model qwen3.8-flash-next:125b-mlx > /Users/sherlock/.hermes/artifacts/test-comparison/flash-smoke-20261216.log 2>&1 < /dev/null &

PID: /Users/sherlock/.hermes/artifacts/test-comparison/runner.pid
Artifacts: /Users/sherlock/.hermes/artifacts/test-comparison/smoke-flash-shim-20261216/

Launch only this turn, without polling. Smoke results remain pending until the detached runner completes; this note makes no smoke pass claim.
