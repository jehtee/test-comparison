# Sponsor ruling: tuning complete (2026-11-30)

Run: `tuning-20261130T033740-streamed-usage`. Job 19's pass condition was met (commit b8dd318, runner launched, Laguna holdout-3 ran). The runner finished all 28 trials per model with no test faults.

- **All 23 non-pass trials are model failures and count.** 21 are `normal_exit` (the model ended its run and the check failed; see the inactivity ruling), and 2 are `repeated_noop` (the same no-op call in a loop; see the ceiling and monitor-contract rulings). Most of them are in planning-large. None needs a rerun.
- **Setups are frozen as selected** for Laguna, Qwen3.8-27B, gemma-4-31b and inkling-2-mini.
- **KAT-Coder and Qwen3.8-Flash-Next are inconclusive** because each failed a holdout. Their selected setups are kept and scored, and the results page discloses them as inconclusive (liveness ruling). Their setups aren't reselected using holdout feedback (DESIGN §4).
- **Devstral and Mistral-Small-4 stay out** under the gate ruling of 2026-11-28.

Next: commit the frozen setups, then run a smoke pilot (one model, one task from each family, on the real route) before the full pilot.
