# Qwen4 freeze and smoke launch

Authorization: results/sponsor-ruling-tuning-qwen4-20261207.md, owner decision step 3.

Frozen through the existing results/setups.json manifest path: qwen4:35b-a3b-nvfp4, candidate 4 from tuning-qwen4-20261207/frozen.json. Exact setup verified against the retained tuning artifact; all existing subjects' entry bytes are unchanged. The holdout status remains inconclusive, as reviewed; this does not prevent the sponsor-authorized freeze.

Setup: context 65,536; reasoning_effort none; temperature 0.7; top_p 0.8; presence_penalty 1.5; session and subagents unchanged/default. Measured median 73.23614093375926 tokens/s.

Shared runner grading/reason helpers now name planning violations, coding failed_tests and disjoint tuning checks in summaries and reports; failures cannot default to "hidden checks passed". Failing synthetic fixture regression added. No page code or page tests edited by this job.

Prelaunch full suite: 191 passed, 5 warnings, 1577 subtests passed (`pytest -q`, 228.33 s).

Smoke uses existing comparison.pilot --smoke --smoke-models qwen4:35b-a3b-nvfp4, the real Adlerbot Ollama route and frozen setup. Only P1 and C1; seeds 1811001 and 1811101. Both configurations use the shared 300,000 completion-token backstop, with no tuning override.

Evidence directory: /Users/sherlock/.hermes/artifacts/test-comparison/smoke-qwen4-20261207
PID file: /Users/sherlock/.hermes/artifacts/test-comparison/runner.pid
Launched with nohup; PID 24101 was written and read back from runner.pid. The single delayed startup check found that the process had already exited; retained artifacts confirm successful completion, not a startup failure. (The initial inspection script used the wrong journal envelope key; artifact inspection corrected that observer error without rerunning inference.)

Result: P1 pass; C1 pass. Both classification.json files retain evidence, submission checks and model/tool telemetry. summary.json records outcomes [pass, pass], smoke true, scored false and calibration_approved false. Journal and trial artifacts are retained in the evidence directory above. No automatic next round was started; sponsor review remains required.
