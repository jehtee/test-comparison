# Scored round regrade, 2026-12-07

Implements the sponsor ruling in `sponsor-ruling-scored-round-20261207.md`.
The only checker change removes every `message` key recursively on both sides
of the outcome comparison in `grade()`. Exception types, numeric types, values,
and state remain compared. Stored diagnostic messages are unchanged.

Verification:

- `python -m unittest discover -s tests -q`: 161 tests passed.
- Criterion 4: all C1–C16 references passed and all 336 clause mutants were
  rejected by their target checks; no validation faults.
- Recompared all 288 coding classifications from stored stdout outcomes and
  bundle oracles, without executing submissions or starting a runner. Retained
  non-outcome failures (submission errors and failed recoveries) unchanged.
- Every original coding `classification.json` is preserved byte-for-byte as
  `classification.orig.json`. Every new coding classification has
  `"regraded": "message-insensitive check, 2026-12-07"`.
- Exactly three statuses changed, all model_failure to pass:
  gemma C1:1 (`trial-0112`), gemma C1:2 (`trial-0304`), and
  flash-next C1:2 (`trial-0368`). No other cell status changed.

Coding passes by replicate:

| Model | Before | After |
| --- | --- | --- |
| Laguna-S-2.1 | [10, 10, 12] | [10, 10, 12] |
| KAT-Coder-V2.5 | [11, 8, 9] | [11, 8, 9] |
| Qwen3.8-27B | [12, 14, 13] | [12, 14, 13] |
| gemma-4-31b | [4, 4, 6] | [5, 5, 6] |
| inkling-2-mini | [8, 10, 11] | [8, 10, 11] |
| Qwen3.8-Flash-Next | [14, 12, 13] | [14, 13, 13] |

The page reads explicitly regraded classifications through the journal's exact
trial evidence path, retaining original cell clocks. The existing page watcher
was restarted and the rendered scored coding grids were parsed to verify all
six models' replicate totals. Overall: 405 pass, 171 model_failure, 0 test_fault.
No median-based ranking changes.

External evidence (under `/Users/sherlock/.hermes/artifacts/test-comparison/`):

- `coding-validation-message-insensitive-20261207/validation.json`
- `scored-20261202T1858/regrade-20261207.json`
- `scored-20261202T1858/regrade-20261207.py` (stored-outcome regrade script)
- `scored-20261202T1858/trial-*/classification.orig.json`
- `site/index.html`

Quiet suite log: `/Users/sherlock/.hermes/cache/scratch/scored-regrade-suite.log`.
