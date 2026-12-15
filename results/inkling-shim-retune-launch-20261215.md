# Inkling-only shim retune launch — 2026-12-15

Owner decision step 2, following sponsor-ruling-inkling-shim-20261215.md. Reuses comparison.qwen4_retune and comparison.tuning; no new tuner or shim. No pilot or automatic freeze. A later turn reviews completion and freezes inkling alone.

Native API capability checks accepted low, medium, high, xhigh and max (HTTP 200; one completion token each, temperature 0.7, explicit num_ctx=65536). Acceptance is not engagement evidence. Boolean true already has the sponsor-approved shim evidence. Capability results: /Users/sherlock/.hermes/artifacts/test-comparison/inkling-think-level-acceptance-20261215.json.

Seven existing value/pair-coverage candidates include false, true and all five accepted levels. The existing six-candidate limit was minimally extended to at least the largest axis's value count, so no accepted thinking value is dropped. Selection, tasks, holdouts, grading, retry and shared runaway backstop remain unchanged. Native thinking is now included in the shared greedy-exclusion guard.

Other axes come unchanged from tuning-20261130T033740-streamed-usage/manifest.json: contexts 80912 and 1048576, default sampling, default session, no subagents. Each shim explicitly pins num_ctx to its candidate context:

| Candidate | think | num_ctx |
|---|---|---|
| 0 | false | 80912 |
| 1 | true | 1048576 |
| 2 | low | 80912 |
| 3 | medium | 80912 |
| 4 | high | 80912 |
| 5 | xhigh | 80912 |
| 6 | max | 80912 |

Each candidate/phase starts comparison.qwen4_shim --model inkling-2-mini, owns port 18084, checks liveness without inference, and stops its own shim on transition/exit. The port was free before launch preparation. No serving-host files or installations are made.

Artifacts: /Users/sherlock/.hermes/artifacts/test-comparison/tuning-inkling-shim-20261215/. Completion writes finished.json, thinking-totals.json and ps-after.json. Only tuning-task requests contribute to per-candidate thinking totals; every enabled candidate must have nonzero thinking. Classified request failures do not independently invalidate an otherwise graded cell (LESSONS). Completion also requires four passing selected holdouts, full coverage without unresolved test faults, selected num_ctx readback (including inkling-2-mini:latest), and byte-unchanged results/setups.json.

Verification: 218 tests and 1582 subtests passed (5 warnings); seven-candidate manifest validated with installed Hermes options without inference; git diff --check passed. Local prelaunch manifest validation first used an unauthorized scratch path, then exposed the old six-candidate validation cap; both corrected before launch. No tuning or holdout result is claimed yet.

Launch from repository root:

    nohup env TMPDIR=/Users/sherlock/.hermes/cache/scratch PYTHONPATH="$PWD" python3 -u -m comparison.qwen4_retune --model inkling-2-mini > /Users/sherlock/.hermes/artifacts/test-comparison/inkling-retune-20261215.log 2>&1 < /dev/null &

PID is written to /Users/sherlock/.hermes/artifacts/test-comparison/runner.pid. No polling after launch, per owner instruction. Review/freeze and frozen-context verification are deferred to the next turn.
