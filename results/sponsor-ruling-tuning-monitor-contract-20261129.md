# Sponsor ruling: tuning halted after Laguna coding-large:1 (2026-11-29)

Previous job (watchdog progress signal + relaunch): **pass**. Suite green (113), runner diff limited to the progress signal, 762cbe5 committed, runner started in tuning-20261129T024126-watchdog-progress.

## Runs

- **Laguna search-0-coding-large:1: model failure.** Journal seq 152–158: tool `3c7d4781…` changed state once, then ran four more times in a row with ok=true and changed=false. That hit loop_limit 4 (`repeated_noop`), and route health was true. This matches DESIGN §6 "demonstrably loops while the inference/tools are healthy". The run is valid and counts. Don't rerun it.

## Test fault (runner, not the model)

- After the model failure, tuning stopped with status `blocked`. `monitor_process` returns the outcome as a string (`"model_failure"`). `Tuning.launch` (tuning.py:539) raises TestFault on any return that is neither 0 nor a dict, and `trial` (line 603) indexes `monitored['reason']`. So any watchdog-classified run halts the round. That breaks criterion 9.
- Tuning has now stopped on the watchdog/monitor path four times, each time on a different defect. Per the momentum guardrail the question is now the path's design, not the next defect. The fix is one contract with one test of every terminal outcome through `Tuning.trial`, not another point patch.
