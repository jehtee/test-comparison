# Sponsor ruling: inkling shim route — 2026-12-15

Job: route inkling-2-mini through the existing Qwen4 shim (owner decision step 1).

**Pass condition met.** Evidence: results/inkling-shim-20261215.md, artifacts `inkling-shim-20261215`.
- 240 thinking characters (native think=true) on a real Hermes job.
- bench_read and bench_write ran; call IDs round-tripped; exact JSON check passed.
- /api/ps context_length 65536; inferctl verify before and after.
- Reused `comparison.qwen4_shim` with `--model`; no new shim, no setup change.

No failed runs to classify. No new kind of failure; LESSONS.md unchanged.

Next: owner decision step 2 for inkling — retune alone through the shim with thinking engaged, then freeze inkling alone (same mechanism as Qwen4, job-49).
