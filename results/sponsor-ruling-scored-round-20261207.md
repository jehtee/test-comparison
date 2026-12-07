# Sponsor ruling: scored round scored-20261202T1858 (2026-12-07)

Job: add `--scored` mode and launch the scored round. **Pass condition met** (154 tests, 576 cells run-major, scored seed base 2010000 disjoint, setups hash matches). The round finished on 2026-12-07: 576/576 cells, 0 retries, 0 recorded test faults, 402 pass, 174 model_failure.

## Rulings on the 174 failures (counted by script over classification.json + bundle/oracle.json)

- **Planning, 77 failures: model failure.** Violations: trace 51, selection 11, cost 6, ordering 5, exclusion 3, others 1 each. `trace` is fully specified in CONTRACT.md ("sorted intersection of the requirement's jobs and assigned jobs"). In a sampled failure (Laguna P9:1) the model left J00 out of precedence entries whose other job wasn't selected.
- **Planning/coding, 4 failed_recoveries (KAT P13:3, P16:1; Laguna C15:2, C16:1): model failure.** Three recoveries were tried and failed, per criterion 9.
- **Qwen3.8-27B C10:1, submission_error AssertionError: model failure.** The submission's own self-check raised at import.
- **Coding, 3 cells: TEST FAULT.** gemma C1:1, gemma C1:2 and flash-next C1:2 differ from the oracle only in the exception message text ("Capacity must be a nonnegative integer" vs "invalid"). CONTRACT.md and PROMPT.md never specify the message; only the starter ledger.py uses "invalid". The checker compares `message` exactly (comparison/coding.py:620/745). A script re-compared all 97 coding failures with messages ignored. Exactly these 3 flip to pass; every other one still fails on behaviour.
- **Remaining 90 coding failures: model failure.** They fail on behaviour (values, state, exception type), not on message.

## Effect

The corrected coding totals are gemma [5,5,6] (was [4,4,6]) and flash-next [14,13,13] (was [14,12,13]). No median-based ranking changes. The fault still has to be fixed before the controls run on the same checks.

## Next

Fix the checker so it compares exception type and not message. Regrade the 3 cells from their stored outcomes (deterministic, no rerun). Then add controls and run them.
