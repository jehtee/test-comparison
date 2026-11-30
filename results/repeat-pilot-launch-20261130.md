# Repeat pilot launch — 2026-11-30

Authorized by sponsor-ruling-resize-smoke-20261130.md under sponsor-ruling-pilot-schedule-20261130.md. Smoke had no test faults.

What this pilot must show: every admitted local model runs the resized ladder through the real Adlerbot route at its frozen setup. Sponsor calibration conditions are level 1 passed by every model, at least two distinct local scores per family, no local top-level pass, and a measured scored-round projection of at most 40 hours. If calibration fails, stop for the owner; no second resize.

Selection: 192 cells, six local models × two families × 16 levels × one run. Pilot seed base 1910000 (P: 1911001–1911016; C: 1911101–1911116). No code, ladders or setups changed.

Artifacts: /Users/sherlock/.hermes/artifacts/test-comparison/resize1-repeat-pilot-20261130
PID file: /Users/sherlock/.hermes/artifacts/test-comparison/runner.pid
Log: /Users/sherlock/.hermes/artifacts/test-comparison/resize1-repeat-pilot-20261130/runner.log

Prepared using python3 -m comparison.pilot --artifacts /Users/sherlock/.hermes/artifacts/test-comparison/resize1-repeat-pilot-20261130 --prepare-only. Prelaunch verification confirmed all 192 cells queued, exact frozen setups, the real route, fresh seeds against existing manifests, and site-state pointing to this pilot.

Launch command: nohup python3 -u -m comparison.pilot --artifacts /Users/sherlock/.hermes/artifacts/test-comparison/resize1-repeat-pilot-20261130 --prepared

Launch detached with stdin redirected from /dev/null and stdout/stderr to runner.log; record its PID in runner.pid and check liveness once at launch. Do not poll. Final outcomes and measured projection remain pending sponsor review; this record makes no calibration claim.
