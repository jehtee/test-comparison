# Sponsor ruling: flash shim retune (owner step 2), 2026-12-16

Pass condition met (tuning-flash-shim-20261216/finished.json: passed, context_verified, setups_unchanged).

- Selected: candidate 5, think=xhigh, num_ctx 87772, temperature 1.0. All four holdouts passed.
- Every think≠false candidate logged non-zero shim thinking chars: true 6,493; low 9,381; medium 6,618; high 7,220; xhigh 16,635; max 7,828. think=false baseline: 0.
- /api/ps context readback was verified for every candidate (context_verified true). The cold-unload fix held.
- Three model failures, all in planning cells (`chain_adjacency`/`chain_terminal` failed by the check): search-0 (think=false) small and large, and search-3 (medium) large. The scripted check failed the model's own plans. This is the same kind as the Qwen4 2026-12-08 ruling (LESSONS), so LESSONS.md is unchanged.
- No test faults.

Next (owner step 2 freeze, then step 3 gate): freeze flash alone in results/setups.json, then run the flash shim smoke, using the same mechanism as the inkling smoke (inkling-shim-smoke-20261215).
