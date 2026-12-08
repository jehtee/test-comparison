# Qwen4-only shim pilot launch — 2026-12-08

Authorized by results/sponsor-ruling-qwen4-shim-smoke-20261208.md (owner step 3). No scored round is authorized or started.

Prepared with `python3 -m comparison.qwen4_pilot --prepare-only`, which invokes the existing comparison.pilot --prepare-only with --subjects qwen4:35b-a3b-nvfp4. Preflight passed: 32 Qwen4-only cells, P1–P16 and C1–C16, one replicate; seeds P=1911001–1911016 and C=1911101–1911116; frozen candidate 3, setup SHA-256 27e3b16c3565b2eb785bee57b1b24aadd718df05ef22b572a06105b5b6465f92; unchanged checks and 300,000-token backstop. Frozen setup and route are compared with commit e365369 before launch.

Historical clarification: resize1-repeat-pilot-20261130 has six subjects and no Qwen4 cells (Qwen4 joined later). Thus it has no literal Qwen4 share to compare. The preflight instead verified that Qwen4's 32 family/level/replicate/seed tuples match every historical subject's allocation exactly. This preserves the sponsor's requested pilot design without inventing historical evidence.

Runner: `nohup python3 -u -m comparison.qwen4_pilot` with canonical scratch TMPDIR, repository PYTHONPATH, stdin /dev/null and stdout/stderr in the run's runner.log. The wrapper calls comparison.pilot --prepared, reuses SmokeShim's owned local process/startup health check/cleanup and the smoke's extracted thinking recorder. No files or installations go on Adlerbot.

Artifacts: /Users/sherlock/.hermes/artifacts/test-comparison/pilot-qwen4-shim-20261208
PID file: /Users/sherlock/.hermes/artifacts/test-comparison/runner.pid

Per-attempt shim-thinking.json and thinking-totals.json retain request IDs, character totals and wire validation. At exit, finished.json requires every cell classified and zero test faults (including retained retry attempts), flags every zero-thinking attempt, and records no scored launch. error.json retains failures; shim-stopped.json records cleanup. Outcomes remain pending; launch is not a post-run pass claim. No polling requested.

Verification: full suite passed, 208 tests and 1,577 subtests (five existing collection warnings). Real prepare-only/preflight passed before detached launch.
