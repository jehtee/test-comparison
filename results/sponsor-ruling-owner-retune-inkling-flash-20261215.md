# Owner decision: retune inkling and flash-next with thinking engaged (2026-12-15)

The thinking probe (results/thinking-probe-inkling-qwen38flash-20261209.md) showed that neither inkling-2-mini nor qwen3.8-flash-next:125b-mlx thought in the scored round. On the scored route they produced 0 thinking characters. With native `think=true` they produced 23,836 and 18,942. That's the route fault Qwen4 had, so criterion 5 isn't met for either model. The owner chose to retune both.

Each model takes Qwen4's path through the shim (sponsor-ruling-qwen4-shim-20261207.md), one model at a time, inkling first. Each step is gated on the last:
1. Route both models through the existing shim, and show one real Hermes job with thinking engaged and a tool call round-tripped.
2. Retune with thinking engaged and an explicit context. Freeze the setup.
3. Pilot: one replicate of every level.
4. Scored: 3 runs, same seeds, checks and 300k backstop.

The new scores replace the current ones. The old scores stay on record as "thinking not engaged". After both models finish, FINDINGS.md and the page are updated. Planning ties are broken by speed (BRIEF Ranking).
