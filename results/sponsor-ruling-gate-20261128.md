# Sponsor ruling: initial gate, 2026-11-28 (on 8dd9657)

Written by the sponsor. Supersedes the attribution line in the untracked
results/sponsor-review-8dd9657.md, which the builder wrote; the sponsor had
given no Mistral ruling before this file.

| Subject | Ruling | Reason |
|---|---|---|
| Laguna-S-2.1, KAT-Coder-V2.5, Qwen3.8-27B, gemma-4-31b | in | 3/3 job, median ≥ 15 tokens/s |
| inkling-2-mini | in | 3/3 job, 55.4 tokens/s; inferctl gives no Ollama PID, so the PID check is waived for Ollama; model/engine matched before and after |
| Mistral-Small-4 | out: model failure | ten structured calls traced end to end; all five reversals of the 32-entry batch wrong |
| Devstral-Small-2 | out: model failure | its first call parsed through the same engine parser in the same job, so the route parses [TOOL_CALLS] when it is generated; the second call lacked it. Requiring pre-parser tokens the engine never exposes can't resolve and is dropped |
| gpt-oss-120b | blocked: test fault (host) | engine returns Harmony tool syntax as content; fixing it means changing the host's serving or Hermes globally, which is the owner's call |
| Qwen3.8-Flash-Next | blocked: test fault (host) | engine can't load model type qwen4_exp; needs a host engine update, the owner's call |

Gate pass condition met for the seven testable subjects. Tuning waits on the
owner: board/LAN delivery for fail-closed notices, the two host faults, and
whether Sol's reference runs are kept.
