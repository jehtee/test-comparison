# Owner decision: retune Qwen4 with real thinking, then the pilot and the scored round (2026-12-07)

Qwen4's tuning selected thinking off. But no candidate actually thought. Over the four tuning cells, `reasoning_effort` xhigh used about 2.2k completion tokens and none used about 2.2k (results/step4-status-qwen4-20261207.md). All six candidates failed planning-large with 324–522-token answers. Ollama's OpenAI route accepts `reasoning_effort` for this model, but nothing shows it engages thinking. The setup was never tested at its best, so criterion 5 isn't met for Qwen4. Its loaded context was also Ollama's default of 64k, not a chosen value.

Also, Qwen4 skipped the pilot that every other model ran. That was a sponsor error in sponsor-ruling-owner-qwen4-20261207.md.

Steps, each gated on the last:
1. Show that thinking engages. Use Ollama's native `think` option, or whatever control the route supports. Pass condition: the thinking tokens or thinking content are visible and much larger than with thinking off, on the same prompt. If no route engages thinking, say so and stop.
2. Retune Qwen4 with thinking modes that really engage and a context set explicitly (up to the size that fits). Freeze the setup.
3. Pilot: one replicate of every level, as the others ran it.
4. Scored: 3 runs of every level, same seeds and checks.

Qwen4's new scores replace the current ones in the ranking. The current scores stay on record as "thinking not engaged". FINDINGS.md is updated after step 4.
