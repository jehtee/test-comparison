# Sponsor ruling: Qwen4 native-thinking shim (owner decision step 2, route fix), 2026-12-07

**Pass condition met.** Real Hermes streaming jobs went through the local shim (results/qwen4-shim-20261207.md). With think=high the shim logged 105 thinking characters; with think=false it logged 0. Both runs round-tripped two tool calls and passed the result check, and /api/ps read back num_ctx=65536. 105 characters is small, but the task was trivial. The step 1 probe already showed 19k–25k characters on a real prompt. Thinking engagement is checked again on the tuning tasks.

**The first think=high job failed its format check.** The model wrapped a bare token in JSON. That was an unscored route check, so it counts against nothing. Both paired runs then used the same explicit JSON contract. LESSONS.md already has the line (Hermes added it), so nothing new is needed.

Next step: retune Qwen4 alone through the shim with engaged thinking and an explicit context, then freeze Qwen4 alone. The pilot follows.
