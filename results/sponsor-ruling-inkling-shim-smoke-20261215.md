# Sponsor ruling: inkling-2-mini shim smoke (owner step 3 gate), 2026-12-15

Pass condition met.

- Smoke (smoke-inkling-shim-20261215): P1 and C1 both passed. There are no model failures and no test faults.
- The shim logged thinking in both cells: P1 had 1,553 characters over 2 requests, and C1 had 11,403 characters over 3 requests.
- finished.json shows setups_unchanged true and pilot_started false. The working tree touches only the report.

No new kind of failure, so LESSONS.md is unchanged.

Next (owner step 3): run the inkling-only pilot through the shim, the same way as the Qwen4 shim pilot (qwen4-shim-pilot-launch-20261208): one replicate of every level, with the same pilot seeds, checks and backstop.
