# Sponsor ruling: inkling-2-mini shim pilot (2026-12-15)

Artifacts: `~/.hermes/artifacts/test-comparison/pilot-inkling-shim-20261215`

**Pass condition met: the pilot passed.** All 32 cells were classified (30 pass, 2 model failures) with zero test faults. No attempt had zero thinking. setups.json is unchanged and no scored run started. The wrapper's own gate reported `passed=false` only because of its "every request complete" rule (see C11).

- **C11 r1 (trial-0026): model failure.** The 4th request streamed 320,021 thinking characters, then Hermes logged "Stream cut: the reasoning turned into a runaway repetition loop". The shim recorded the cut as `BrokenPipeError`, `complete` was missing, so `valid=false`. Settings were correct (think=max, num_ctx 65536). ledger.py was never written, and the grader returned KeyError. sponsor-ruling-pilot-stop-20261130.md covers this kind of failure.
- **C13 r1 (trial-0028): model failure.** It ran to normal exit with valid thinking evidence (167,050 chars). The grader ran the submitted code, and it failed the hidden clauses.
- **Gate misread, second time.** sponsor-ruling-qwen4-shim-scored-20261209.md ruled this rule stricter than the pass condition but left the code alone. Now that it has recurred, the fix goes in the shared code (`comparison/qwen4_smoke.py::thinking_pilot`). An attempt is valid when every request has the frozen think and num_ctx. An incomplete or errored request is still recorded as evidence, but it doesn't invalidate the attempt.

Next: fix that rule, recompute this pilot's `finished.json` (it must show `passed=true` with no change to outcomes), then run the inkling scored round on the shim.
