# Sponsor ruling: thinking probe, inkling-2-mini and Qwen3.8 flash — 2026-12-09

Job: owner-directed probe (note of 2026-12-08), method of results/qwen4-thinking-probe-20261207.md.

**Pass condition met.** Six completed calls, three per model, thinking chars and completion tokens recorded; frozen setup hashes match scored-20261202T1858.

| Model | Scored OpenAI route | Native think=false | Native think=true | Verdict |
|---|---|---|---|---|
| inkling-2-mini | 0 chars / 8,192 tok (`reasoning_effort=minimal`) | 0 / 8,192 | 23,836 / 8,192 | not engaged in scored round |
| qwen3.8-flash-next:125b-mlx | 0 / 6,031 (`reasoning_effort=medium`) | 0 / 8,192 | 18,942 / 8,192 | not engaged in scored round |

No failed runs to classify. No setups or scores changed. Same finding as Qwen4 (LESSONS line generalised): on the Ollama OpenAI route, `reasoning_effort` does not engage thinking.

Next: per the owner's note, stop and ask the owner whether to retune these two models with engaged thinking. FINDINGS.md waits on that answer.
