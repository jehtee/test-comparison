# Flash shim scored launch — owner step 4 (2026-12-16)

Authorization: results/sponsor-ruling-flash-shim-pilot-20261216.md and the owner's scored-launch instruction.

Artifacts: /Users/sherlock/.hermes/artifacts/test-comparison/scored-flash-shim-20261216
Prepared manifest: run/manifest.json. Preflight: preflight.json, passed=true, 96 cells.
Round: scored-20261202T1858.

Preflight verified flash-only P1–P16 and C1–C16, three replicates, with family/level/replicate/seed allocation identical to every original subject in scored-20261202T1858/manifest.json. All prepared configs use frozen candidate 5, think=xhigh, num_ctx=87772, the local shim, and the unchanged 300,000-token backstop. Frozen setup matches commit 7739fff. No checks were changed; no deployment, installation, or artifact storage on Adlerbot.

Frozen setup SHA-256 (comparison.tuning.fingerprint): 251dd809cf1a68b2c6ea6aa1771e34b7a77b0952cf7b90367d6c5aa22f897609
results/setups.json file SHA-256: 041e8cefc621f6393679147b2b5a71e55aa8277bbb29c6a4945af5101ab26f68
results/setups.json is unchanged.

The existing comparison.qwen4_pilot --scored lifecycle now authorizes flash and selects its original scored manifest. It still delegates preparation/execution to comparison.pilot --prepare-only / --prepared; no copied mechanism or new launcher. The unchanged exit gate includes original and retry classifications, request settings, loaded context, zero-thinking attempts, and frozen-setup preservation.

Verification: pytest -q --tb=short --disable-warnings: 253 passed, 1,585 subtests passed, 5 warnings. git diff --check passed. Preparation acquired the runner lock; local shim port 18084 was available. A test fixture initially hit authorized artifact-root isolation before its intended argument guard; fixed the fixture boundary and reran the full suite successfully.

Prepared with:

    TMPDIR=/Users/sherlock/.hermes/cache/scratch /Users/Shared/agent-tools/venv/bin/python -m comparison.qwen4_pilot --model qwen3.8-flash-next:125b-mlx --scored --subjects qwen3.8-flash-next:125b-mlx --round scored-20261202T1858 --artifacts /Users/sherlock/.hermes/artifacts/test-comparison/scored-flash-shim-20261216 --prepare-only

Detached launch uses nohup with the same arguments, replacing --prepare-only with --prepared. Output: artifacts directory's runner.log. PID: /Users/sherlock/.hermes/artifacts/test-comparison/runner.pid. No polling this turn.

Completion is pending execution, not claimed at launch. Acceptance at finished.json: all 96 cells classified as pass/model_failure; zero test faults including retained retries; passed=true; every attempt's ps-loaded.json verifies context_length 87772; zero-thinking attempts retained and their cells listed; results/setups.json unchanged. The lifecycle writes finished.json or error.json and stops its owned shim on exit.
