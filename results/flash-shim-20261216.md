# Flash shim route — 2026-12-16

Status: cold-load retry prepared for detached execution; no pass claimed.

Owner decision, second model, step 1 retry. The existing inkling-shim-20261215/run.py now accepts --unload-before-job: after the same acceptance probes and identity preflight, it sends model=qwen3.8-flash-next:125b-mlx, keep_alive=0 to Ollama /api/generate, saves /api/ps as ps-unloaded.json and requires flash to be absent before the real Hermes job.

Everything else is unchanged: comparison.qwen4_shim, think=true, num_ctx=65536, the same job and verify.py. No retune or installation on Adlerbot.

Driver: /Users/sherlock/.hermes/artifacts/test-comparison/flash-shim-20261216/finish.py
Retry artifacts: /Users/sherlock/.hermes/artifacts/test-comparison/flash-shim-20261216/retry-cold
PID: /Users/sherlock/.hermes/artifacts/test-comparison/runner.pid

The previous resident-context evidence stays in the parent artifact directory. The driver will replace this report with the verified outcome and commit it without pushing. It requires unloaded evidence, the unchanged verifier's thinking/tools/call-ID/exact-check/context gates, and byte-for-byte unchanged results/setups.json. A cold-load context of 262144 is reported as "MLX runner ignores num_ctx", without a workaround.
