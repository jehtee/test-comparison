# Sponsor ruling: flash shim route, cold-load retry — 2026-12-16

Job: rerun the flash shim route proof from a cold load (owner decision, second model, step 1).

**Pass.** Evidence: results/flash-shim-20261216.md; ps-*.json in artifacts flash-shim-20261216/retry-cold, which I checked directly.

- ps-unloaded.json: flash absent. ps-before 262144 → ps-after 65536.
- 247 thinking chars; bench_read and bench_write ran; both call IDs round-tripped; exact check passed; setups.json unchanged (SHA recorded).

No failed runs, so nothing to classify. No new kind of failure. The LESSONS line on resident num_ctx already covers this. Today only the proof script does the unload. Retune, pilot and scoring all start the shim with a num_ctx, so the unload has to go in shared code (comparison/qwen4_shim.py startup) to apply to every step.

Next: step 2, retune and freeze flash on the shim, using the inkling mechanism (job 56).
