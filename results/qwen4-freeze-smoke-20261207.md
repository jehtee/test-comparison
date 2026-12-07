# Qwen4 freeze and smoke launch

Authorization: results/sponsor-ruling-tuning-qwen4-20261207.md, owner decision step 3.

Frozen through the existing results/setups.json manifest path: qwen4:35b-a3b-nvfp4, candidate 4 from tuning-qwen4-20261207/frozen.json. Exact setup verified against the retained tuning artifact; all existing subjects' entry bytes are unchanged. The holdout status remains inconclusive, as reviewed; this does not prevent the sponsor-authorized freeze.

Setup: context 65,536; reasoning_effort none; temperature 0.7; top_p 0.8; presence_penalty 1.5; session and subagents unchanged/default. Measured median 73.23614093375926 tokens/s.

Shared runner grading/reason helpers now name planning violations, coding failed_tests and disjoint tuning checks in summaries and reports; failures cannot default to "hidden checks passed". Failing synthetic fixture regression added. No page code or page tests edited by this job.

Prelaunch full suite: 191 passed, 5 warnings, 1577 subtests passed (`pytest -q`, 228.33 s).

Smoke uses existing comparison.pilot --smoke --smoke-models qwen4:35b-a3b-nvfp4, the real Adlerbot Ollama route and frozen setup. Only P1 and C1; seeds 1811001 and 1811101. Both configurations use the shared 300,000 completion-token backstop, with no tuning override.

Evidence directory: /Users/sherlock/.hermes/artifacts/test-comparison/smoke-qwen4-20261207
PID file: /Users/sherlock/.hermes/artifacts/test-comparison/runner.pid
Classification and evidence will be retained in journal.jsonl and trial-0000 / trial-0001 (classification.json, grading-summary.json, worker logs and identity telemetry). Completion requires both cells classified; launch alone is not a completed smoke. Sponsor review remains required; no next round is authorized automatically.
