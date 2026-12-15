# Sponsor ruling: inkling shim retune — 2026-12-15

Run: `tuning-inkling-shim-20261215` (owner decision step 2). Runner gate `finished.json passed=false`, `context_verified=false`.

**Pass condition not met.**
- Thinking engaged: met. Every think≠false candidate logged non-zero thinking (true 15,786; low 6,001; medium 9,174; high 11,919; xhigh 17,328; max 17,699; false 0).
- Context: **test fault.** The candidates pinned num_ctx 80912 (and 1048576), but `/api/ps` shows 65536. The engine caps inkling at 65536, so every candidate really ran at 65536. Those context values came from the old OpenAI-route manifest.
- Selection: all 7 candidates passed 4/4 tuning cells. The tuner's rule (passes, then speed) picked candidate 0, think=false, at 61.1 tok/s. The owner decision requires thinking engaged, so think=false was only a baseline. The same rule restricted to think≠false picks **candidate 6, think=max** (54.2 tok/s; the others are 48.5–52.3). Its holdout hasn't run.
- No model failures. setups.json unchanged.

Next: freeze inkling as candidate 6 (shim, think=max, default sampling) at num_ctx 65536. Run candidate 6's four holdouts first, with num_ctx 65536; the freeze goes ahead only if they pass.
