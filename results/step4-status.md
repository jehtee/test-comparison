# Step 4 tuning status

Status: stopped before pilot — TestFault: worker stopped; review monitor evidence: {'outcome': 'pass', 'reason': 'normal_exit', 'returncode': 0}
All outcomes are provisional; sponsor adjudications have not been fabricated.
Evidence: `/Users/sherlock/.hermes/artifacts/test-comparison/tuning-20261129T025615-monitor-contract`

## Frozen setups

- `TensorFold/Laguna-S-2.1-MLX-4bit`: not frozen
- `mlx-community/KAT-Coder-V2.5-Dev-OptiQ-4bit`: not frozen
- `mlx-community/Qwen3.8-27B-4bit`: not frozen
- `mlx-community/gemma-4-31b-it-4bit`: not frozen
- `inkling-2-mini`: not frozen
- `qwen3.8-flash-next:125b-mlx`: not frozen

## Attempts

| Attempt | Provisional result | Evidence |
|---|---|---|
| /Users/sherlock/.hermes/artifacts/test-comparison/tuning-20261129T024126-watchdog-progress/subject-0/search-0-planning-small:1 | pass | /Users/sherlock/.hermes/artifacts/test-comparison/tuning-20261129T024126-watchdog-progress/subject-0/search-0-planning-small |
| /Users/sherlock/.hermes/artifacts/test-comparison/tuning-20261129T024126-watchdog-progress/subject-0/search-0-planning-large:1 | pass | /Users/sherlock/.hermes/artifacts/test-comparison/tuning-20261129T024126-watchdog-progress/subject-0/search-0-planning-large |
| /Users/sherlock/.hermes/artifacts/test-comparison/tuning-20261129T024126-watchdog-progress/subject-0/search-0-coding-small:1 | pass | /Users/sherlock/.hermes/artifacts/test-comparison/tuning-20261129T024126-watchdog-progress/subject-0/search-0-coding-small |
| /Users/sherlock/.hermes/artifacts/test-comparison/tuning-20261129T024126-watchdog-progress/subject-0/search-0-coding-large:1 | model_failure | /Users/sherlock/.hermes/artifacts/test-comparison/tuning-20261129T024126-watchdog-progress/subject-0/search-0-coding-large |
| /Users/sherlock/.hermes/artifacts/test-comparison/tuning-20261129T025615-monitor-contract/subject-0/speed-0:1 | pass | /Users/sherlock/.hermes/artifacts/test-comparison/tuning-20261129T025615-monitor-contract/subject-0/speed-0 |
| /Users/sherlock/.hermes/artifacts/test-comparison/tuning-20261129T025615-monitor-contract/subject-0/search-1-planning-small:1 | pass | /Users/sherlock/.hermes/artifacts/test-comparison/tuning-20261129T025615-monitor-contract/subject-0/search-1-planning-small |
| /Users/sherlock/.hermes/artifacts/test-comparison/tuning-20261129T025615-monitor-contract/subject-0/search-1-planning-large:1 | model_failure | /Users/sherlock/.hermes/artifacts/test-comparison/tuning-20261129T025615-monitor-contract/subject-0/search-1-planning-large |

No pilot or scored run was started. Raw evidence remains outside git.
