# Qwen4-only shim retune launch

Owner decision step 2; sponsor ruling: sponsor-ruling-qwen4-shim-20261207.md.

Runner: `comparison.qwen4_retune`, wrapping the existing `comparison.tuning.Tuning` without replacing selection, fixtures, holdouts, grading, fault retry or the shared 300,000-token runaway backstop.

Six existing value/pair-coverage candidates use native think=false/low/high/xhigh, each explicitly pinned to num_ctx=65536 by its locally owned shim. The other axes are copied from the prior Qwen4 discovery manifest: context 65536, the two published non-greedy sampling settings, default session and no subagents. No thinking+greedy combination is offered. Raw speed-probe overrides flatten SDK extra_body so the probes use the same native thinking control as agent tasks.

The runner starts and checks a local shim for each candidate/phase, stops it on transition and at exit, and retains separate task/speed/holdout logs. Only tuning-task logs contribute to per-candidate thinking totals. No scripts, artifacts or installations go on the inference host. The retained route-check shim occupying port 18084 was identified and stopped before verification; it is not reused by this run.

Artifacts: `/Users/sherlock/.hermes/artifacts/test-comparison/tuning-qwen4-shim-20261208/`. Completion writes `finished.json`, `thinking-totals.json`, `ps-after.json`, existing tuning classifications, holdouts and the provisional selection. The completion gate requires all four selected holdouts to pass, full candidate coverage, no unresolved test faults, nonzero task thinking for every enabled candidate, explicit context readback, and unchanged setups.json. No automatic freeze or pilot occurs. A later turn reviews these results and freezes Qwen4 alone.

Verification before launch: 202 tests and 1577 subtests passed (5 warnings); six-candidate manifest validated against the installed Hermes constructor without inference; `git diff --check` passed; setups.json unchanged. The first suite invocation exposed the retained shim's occupied port; after stopping it the full suite passed.
