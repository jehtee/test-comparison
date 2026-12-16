# Inkling-only shim pilot launch — 2026-12-15

Authorized by results/sponsor-ruling-inkling-shim-smoke-20261215.md (owner step 3). Pilot only; no scored run is authorized or started.

Preflight passed with `python3 -m comparison.qwen4_pilot --model inkling-2-mini --prepare-only`: 32 inkling-only cells, P1–P16 and C1–C16, one replicate; seeds P=1911001–1911016 and C=1911101–1911116. Allocation matches every subject in the historical repeat pilot. Checks are unchanged; shared generation backstop is 300,000 tokens.

Frozen setup and route match commit cb66810, candidate 6, from results/setups.json: local port 18084, think=max, num_ctx=65536. Setup SHA-256: 8edd1b51b36a5afe5db1c8aef55545ec220fcdeffe359fde075f9cfa3338eae4. results/setups.json is unchanged.

Runner: `nohup python3 -u -m comparison.qwen4_pilot --model inkling-2-mini --prepared`, with canonical scratch TMPDIR, repository PYTHONPATH, stdin /dev/null, stdout/stderr in runner.log. The existing wrapper is parameterized in place; it calls comparison.pilot --prepared using SmokeShim's owned process/startup health check/cleanup and the shared thinking recorder, with frozen model-specific think/context controls. Nothing is installed or stored on Adlerbot.

Artifacts: /Users/sherlock/.hermes/artifacts/test-comparison/pilot-inkling-shim-20261215
PID file: /Users/sherlock/.hermes/artifacts/test-comparison/runner.pid

At exit, finished.json requires all 32 cells classified and zero test faults, including retained retry attempts; every zero-thinking attempt is explicitly flagged. It also checks setup bytes unchanged and records scored_started=false. Per-attempt shim-thinking.json, thinking-totals.json, error.json and shim-stopped.json retain evidence. Outcomes are pending, not a post-run pass claim. No polling after launch.

Verification: full suite passed (228 tests, 1,582 subtests; five collection warnings). Real prepare-only/preflight passed; port 18084 was available before launch.
