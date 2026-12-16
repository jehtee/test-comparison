# Flash-only shim retune launch — 2026-12-16

Owner decision, second model step 2, following sponsor-ruling-flash-shim-cold-20261216.md. Reuses comparison.qwen4_retune and comparison.tuning, including their existing disjoint tuning tasks, selection, holdouts, speed measurement and retry machinery. No pilot, automatic freeze or serving-host installation.

Shared comparison.qwen4_shim startup now sends native /api/generate keep_alive=0 and confirms absence through /api/ps before binding its serving socket. This applies to tuning, pilot and scoring. Regression coverage checks unload, resident polling and absence before serving; lifecycle tests use a local fake upstream, not Adlerbot.

All non-thinking axes retain the existing flash discovery space from tuning-20261130T033740-streamed-usage/manifest.json. Candidate generation filters forbidden thinking+greedy combinations before value/pair coverage. Think=false is measured as a baseline but excluded from selection for this owner-directed flash run; all other ranking rules are unchanged. Holdouts open in the same runner after selection.

| Candidate | think | explicit num_ctx | temperature |
|---|---|---|---|
| 0 | false | 87772 | 0 |
| 1 | true | 262144 | 1.0 |
| 2 | low | 87772 | 1.0 |
| 3 | medium | 87772 | 1.0 |
| 4 | high | 87772 | 1.0 |
| 5 | xhigh | 87772 | 1.0 |
| 6 | max | 87772 | 1.0 |

The runner owns port 18084 per candidate/phase and stops its own shim on transition/exit; it never reuses another listener. Each flash task/speed phase reads back /api/ps, retains ps-N-PHASE.json and rejects a context mismatch. Completion requires every candidate's task context readback, selected context readback, nonzero task thinking chars for every enabled candidate, four passing chosen holdouts, no unresolved test faults, complete coverage and byte-unchanged results/setups.json. thinking-totals.json and finished.json report total shim thinking characters per candidate; no engagement or completion result is claimed before the runner finishes.

Verification: full suite 236 tests and 1582 subtests passed (5 existing collection warnings). Seven-candidate manifest validated against installed Hermes options without inference. Prelaunch validation initially exposed illegal greedy combinations, now filtered and regression-tested; validation also rejected a scratch manifest outside the authorized artifact root, then passed at the authorized path. git diff --check passed. setups.json remains unchanged; flash-only freeze belongs to a later turn.

Artifacts: /Users/sherlock/.hermes/artifacts/test-comparison/tuning-flash-shim-20261216/

Launch from repository root:

    nohup env TMPDIR=/Users/sherlock/.hermes/cache/scratch PYTHONPATH="$PWD" python3 -u -m comparison.qwen4_retune --model qwen3.8-flash-next:125b-mlx > /Users/sherlock/.hermes/artifacts/test-comparison/flash-retune-20261216.log 2>&1 < /dev/null &

Write $! to /Users/sherlock/.hermes/artifacts/test-comparison/runner.pid and end the turn without polling, as directed. Later review reports actual thinking totals, candidate contexts and holdout results before freezing flash alone.
