# Inkling shim scored launch — owner step 4 (2026-12-15)

Authorization: results/sponsor-ruling-inkling-shim-pilot-20261215.md and the owner's scored-launch instruction.

Artifacts: /Users/sherlock/.hermes/artifacts/test-comparison/scored-inkling-shim-20261215
Prepared manifest: run/manifest.json. Preflight: preflight.json, passed=true.
Round: scored-20261202T1858.

Preflight verified 96 inkling-only cells: P1–P16 and C1–C16, three replicates. Family/level/replicate/seed tuples match inkling and all six original subjects in scored-20261202T1858/manifest.json. Every prepared config retains frozen candidate 6, think=max, num_ctx=65536, the local shim route, and the unchanged 300,000-token backstop. Checks and execution reuse comparison.pilot; no deployment, installation or file storage on Adlerbot.

Frozen setup SHA-256 (comparison.tuning.fingerprint): 8edd1b51b36a5afe5db1c8aef55545ec220fcdeffe359fde075f9cfa3338eae4
results/setups.json file SHA-256: 1d5944abb9a23acf2d0da2cbc602bab752e7d4f4d5a0d961d415e6f281319ef4
The frozen setup matches commit cb66810; results/setups.json is unchanged.

Shared gate fix: thinking_pilot validates request think/num_ctx, not completion. Incomplete/error requests remain in the original shim log. The pilot's retained request IDs were replayed through that shared evidence collector without inference; all evidence fields other than valid were preserved. Recomputed pilot-inkling-shim-20261215/finished.json reports passed=true, unchanged outcomes (30 pass, 2 model_failure), no zero-thinking cells, and setups_unchanged=true.

The existing scored lifecycle now selects the historical manifest by model and verifies the requested round against that manifest, rather than requiring Qwen4's prior manifest/round in shared code. Preparation and execution still delegate to comparison.pilot --prepare-only / --prepared.

Verification: pytest -q --tb=short --disable-warnings: 232 passed, 1,582 subtests passed, 5 warnings. git diff --check passed. Runner lock and local shim port were available before preparation.

Prepared with:

    TMPDIR=/Users/sherlock/.hermes/cache/scratch /Users/Shared/agent-tools/venv/bin/python -m comparison.qwen4_pilot --model inkling-2-mini --scored --subjects inkling-2-mini --round scored-20261202T1858 --artifacts /Users/sherlock/.hermes/artifacts/test-comparison/scored-inkling-shim-20261215 --prepare-only

Detached launch: nohup with the same arguments, replacing --prepare-only with --prepared. Output goes to runner.log in the artifacts directory; PID goes to /Users/sherlock/.hermes/artifacts/test-comparison/runner.pid. No polling this turn.

Completion is pending execution, not claimed at launch. Acceptance at finished.json: all 96 cells classified as pass/model_failure, zero test faults including retained retries, valid frozen request settings, every zero-thinking attempt retained and its cell listed, passed=true, and unchanged setups.json. The shared lifecycle writes finished.json or error.json and stops its owned shim on exit.
