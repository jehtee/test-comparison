# Sponsor ruling: flash shim route proof, 2026-12-16

Job: route qwen3.8-flash-next:125b-mlx through the existing shim (owner decision, second model, step 1).

Verdict: **not passed: test fault.** The model did nothing wrong.

- Met: native think accepts false, true, low…max. The real Hermes job thought (79 + 71 + 587 = 737 chars), bench_read and bench_write ran, call IDs round-tripped, the exact check passed, and setups.json didn't change.
- Missed: `/api/ps` showed context_length 262144, not the requested 65536. `ps-before.json` already showed flash resident at 262144 with an infinite keep-alive. The shim sent num_ctx 65536 on all 3 requests, but Ollama kept the resident runner and didn't reload. The route can't set context while the model is already loaded.
- Fix: unload flash through the serving API (keep_alive 0) before the job, check that `/api/ps` no longer lists it, then rerun the same proof. Change nothing else. If `/api/ps` still shows 262144 after a cold load, the MLX runner ignores num_ctx. That would need its own ruling before any retune.
