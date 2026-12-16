# Sponsor ruling: flash shim smoke — 2026-12-16

Job: freeze flash (candidate 5: xhigh, num_ctx 87772) and run its shim smoke (owner decision, second model, steps 2–3).

**Fail: test fault.** Evidence: artifacts `smoke-flash-shim-20261216` (error.json, shim/ps-3-smoke.json, run/journal.jsonl).

- Freeze: done in 7739fff, flash only. Accepted.
- P1 and C1 both passed, with thinking engaged (2685 and 15772 chars). The shim sent num_ctx 87772 on all 5 requests.
- `/api/ps` showed context_length 262144, not 87772. The runner raised "resident num_ctx differs from candidate". No finished.json; pilot_started false.
- Cause: the shim unloads flash at startup (job 64). After that, the pilot's per-attempt load gate (`controller(... 'switch' ...)`, comparison/pilot.py:198, "loading"→"ready" 52 s) reloads flash at Ollama's default 262144. The shim's num_ctx then never reaches a load (LESSONS: resident num_ctx).
- Classification: test fault for both cells. They don't count, and the smoke is redone.

Lever change: jobs 63 and 64 both fixed this with an unload. A third unload-timing fix isn't allowed. The load gate itself now has to load the model at the frozen num_ctx and check `/api/ps` before the cell runs. It goes in pilot.py, which pilot and scoring share.

Open, not blocking: the Qwen4 and inkling shim scored runs kept no `/api/ps` record. Inkling is capped at 65536 (LESSONS), so its context matches. Qwen4's resident context during scoring is unverified. I'll rule on that once the flash smoke passes.
