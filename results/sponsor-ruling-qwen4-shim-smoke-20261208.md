# Sponsor ruling: Qwen4 shim freeze and smoke (owner step 3 gate), 2026-12-08

Pass condition met.

- Freeze (e365369): the setups.json diff touches only `qwen4:35b-a3b-nvfp4`. It records the shim route, think=xhigh, num_ctx 65536, temp 1.0, top_p 0.95, presence_penalty 0.0, and candidate 3 from tuning-qwen4-shim-20261208.
- Smoke (smoke-qwen4-shim-20261208): P1 and C1 both passed, so there are no model failures and no test faults. The shim logged thinking in both cells: P1 had 2,987 characters over 2 requests, and C1 had 156,248 characters over 4 requests.

No new kind of failure, so LESSONS.md is unchanged.

Next (owner step 3): run the Qwen4-only pilot through the shim. It runs one replicate of every level, with the same pilot seeds and checks the other models had in resize1-repeat-pilot-20261130.
