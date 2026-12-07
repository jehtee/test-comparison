# Qwen4 scored launch (owner decision step 4)

Authorization: results/sponsor-ruling-smoke-qwen4-20261207.md and the owner's scored-launch instruction.

Run: /Users/sherlock/.hermes/artifacts/test-comparison/scored-qwen4-20261207T130652
Round: scored-20261202T1858 (manifest and every cell).

Selection verified against the original scored manifest: 96 Qwen4-only cells, planning and coding levels 1–16, three replicates each, identical family/level/replicate/seed combinations. Frozen candidate 4 from results/setups.json: 65,536 context, reasoning_effort none, temperature 0.7, top_p 0.8, presence_penalty 1.5. Every prepared configuration retains the shared 300,000-token ceiling; checks, monitored launcher, liveness watchdog and evidence paths are unchanged.

The existing comparison.pilot scored entrypoint now accepts --subjects and --round. Its existing --prepared path skips retained classification.json files and reconciles missing journal outcomes, following the controls runner pattern. It uses the latest attempt when resuming. Regression coverage verifies the subject filter and classification/evidence preservation across repeated resumes. Smoke/pilot restart restrictions are unchanged.

Prelaunch full suite: 193 passed, 1,577 subtests passed, 5 warnings (pytest -q --tb=short --disable-warnings, 230.14 seconds). An initial new resume fixture omitted its trial directory; the fixture was corrected before the passing full-suite run.

Page merge verified with the real prepared manifest: all 576 existing scored cells unchanged, 96 Qwen4 cells added to the original round. No other model's artifacts or results were edited. The existing page computes planning/coding scores, spread and per-level median time from the merged evidence; final Qwen4 scores remain pending execution.

Launch used nohup, the shared tools Python, TMPDIR=/Users/sherlock/.hermes/cache/scratch, and --prepared. Hermes tracks the detached process with persistence across session release. PID 30110 was written to /Users/sherlock/.hermes/artifacts/test-comparison/runner.pid and read back during the single delayed startup check. After approximately 30 seconds, PID 30110 was alive and planning level 1 replicate 1 was running. No further polling was performed.

Launch/resume command (run with nohup and redirected runner.log for detachment):

    /Users/Shared/agent-tools/venv/bin/python -m comparison.pilot --artifacts /Users/sherlock/.hermes/artifacts/test-comparison/scored-qwen4-20261207T130652 --scored --subjects qwen4:35b-a3b-nvfp4 --round scored-20261202T1858 --prepared

Completion acceptance remains pending: all 96 Qwen4 cells must be pass or model_failure, with zero open test faults; failures must name their failing check, retained evidence must include route/tokens/wall time, and the page must show completed planning/coding scores with spread and median time per level alongside unchanged other-model results. No completion claim is made at launch.
