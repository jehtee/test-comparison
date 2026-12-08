# Sponsor ruling: Qwen4 thinking probe (owner decision step 1), 2026-12-07

**Pass condition met.** Native Ollama `/api/chat` `think=true` and every named level emit 19k–25k thinking characters against zero with `think=false`, on the same prompt (results/qwen4-thinking-probe-20261207.md). Every OpenAI-route control, including a real Hermes `extra_body.think=true` request, emits none. So Hermes can't send a working control on its current route. That's a test fault in the route, not a model failure. LESSONS.md already holds the line (Engines and host).

Step 1 says stop only if *no* route engages. The native route does, so step 2 goes ahead. First the route is fixed, as one change: a small OpenAI→native translation shim on the test machine (not on Adlerbot), used only for Qwen4. It forwards Hermes's chat-completions requests to `/api/chat` with `think` and an explicit `num_ctx`, and maps thinking, tool calls and usage back. The shim is part of Qwen4's recorded setup. Retuning starts only once one real Hermes job through the shim shows thinking engaged and a tool call round-tripped.

Caveat for findings: the other Ollama subjects (inkling-2-mini, qwen3.8-flash-next) used the same OpenAI route. Whether their thinking engaged hasn't been verified. The findings note must say so. This ruling doesn't widen the owner's decision.
