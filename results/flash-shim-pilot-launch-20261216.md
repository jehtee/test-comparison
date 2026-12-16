# Flash-only shim pilot launch — 2026-12-16

Authorized by results/sponsor-ruling-flash-shim-smoke-retry-20261216.md (owner decision, second model, step 3). Pilot only; no scored run is authorized or started.

Preflight passed with `python3 -m comparison.qwen4_pilot --model qwen3.8-flash-next:125b-mlx --prepare-only`: 32 flash-only cells, P1–P16 and C1–C16, one replicate; seeds P=1911001–1911016 and C=1911101–1911116. Allocation matches every historical repeat-pilot subject. Checks are unchanged; the shared generation backstop is 300,000 tokens.

Frozen candidate 5 matches commit 7739fff and results/setups.json: local shim port 18084, think=xhigh, num_ctx=87772.
Setup SHA-256: 251dd809cf1a68b2c6ea6aa1771e34b7a77b0952cf7b90367d6c5aa22f897609
Unchanged results/setups.json file SHA-256: 041e8cefc621f6393679147b2b5a71e55aa8277bbb29c6a4945af5101ab26f68

Runner: `nohup python3 -u -m comparison.qwen4_pilot --model qwen3.8-flash-next:125b-mlx --prepared`, with canonical scratch TMPDIR, repository PYTHONPATH, stdin /dev/null and stdout/stderr in runner.log. The existing wrapper calls comparison.pilot --prepared using SmokeShim's owned lifecycle, the shared thinking recorder, and the shared load gate that pins and verifies num_ctx. Its existing model selection/preflight is extended for flash in place; no launcher is added. Nothing is installed or stored on Adlerbot.

Artifacts: /Users/sherlock/.hermes/artifacts/test-comparison/pilot-flash-shim-20261216
PID file: /Users/sherlock/.hermes/artifacts/test-comparison/runner.pid

At exit, finished.json requires all 32 cells classified with zero test faults, including retained retry attempts. Every attempt's ps-loaded.json must show the selected model resident at its frozen context (87772); missing or mismatched context fails the gate. Each attempt retains shim-thinking.json; zero-thinking attempts are explicitly flagged. The gate checks setup bytes unchanged and records scored_started=false. Outcomes are pending; this is not a post-run pass claim. No polling after launch.

Verification: 246 tests and 1,585 subtests passed (five collection warnings). Real prepare-only/preflight passed. results/setups.json has no git diff. Port 18084 was available and no previous runner PID was present before launch.
