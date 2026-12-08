# Qwen4 shim scored launch — owner step 4

Authorization: results/sponsor-ruling-qwen4-shim-pilot-20261208.md and the owner's scored-launch instruction.

Run directory: /Users/sherlock/.hermes/artifacts/test-comparison/scored-qwen4-shim-20261208
Prepared manifest: run/manifest.json; prelaunch evidence: preflight.json.
Round: scored-20261202T1858.

Prelaunch gate passed: exactly 96 Qwen4-only cells, planning/coding levels 1–16 with three replicates. Family/level/replicate/seed tuples match the prior Qwen4 scored manifest and every subject in the original scored round. All prepared configs retain frozen candidate 3, xhigh thinking, the local shim route and the shared 300,000-token backstop. The frozen setup matches commit e365369. Checks and monitored execution remain the existing comparison.pilot path.

comparison.qwen4_pilot now accepts the scored selection/round/artifact arguments and delegates both --prepare-only and --prepared to that existing entrypoint. Its existing shim ownership, per-attempt thinking collection, cleanup and completion gate are reused, not copied. Per-attempt shim-thinking.json now explicitly flags zero_thinking; finished.json lists every zero-thinking cell and requires all classifications to be pass/model_failure, no test faults, and valid thinking evidence. Zero thinking is flagged, not silently discarded or itself graded as a model failure.

Verification: full suite 211 passed, 1,577 subtests passed, 5 warnings (pytest -q --tb=short --disable-warnings). git diff --check passed. The runner lock and local shim port were available before preparation. No deployment, installation or file write on Adlerbot is involved; only the existing inference/controller requests are used. The historical scored-qwen4-20261207 run and results/scored-qwen4-20261207.json are not modified.

Prepared with the shared tools Python and canonical scratch TMPDIR:

    /Users/Shared/agent-tools/venv/bin/python -m comparison.qwen4_pilot --artifacts /Users/sherlock/.hermes/artifacts/test-comparison/scored-qwen4-shim-20261208 --scored --subjects qwen4:35b-a3b-nvfp4 --round scored-20261202T1858 --prepare-only

Detached launch uses the same command with --prepared instead of --prepare-only, under nohup, with runner.log in the new run directory and its PID written to /Users/sherlock/.hermes/artifacts/test-comparison/runner.pid. No polling is authorized this turn.

Completion acceptance is pending execution: all 96 cells classified, zero test faults, and every zero-thinking cell flagged. The runner writes finished.json or error.json and always stops its owned shim when execution exits.
