# Tuning discovery — 2026-11-29

Read-only metadata discovery produced a checked manifest for the six admitted subjects. No models were loaded during discovery. Retained gate events supply all four watchdog phase baselines; bootstrap policy deadlines are not measurements.

Manifest: `/Users/sherlock/.hermes/artifacts/test-comparison/tuning-20261129-metadata-retry1/manifest.json`

Each model has six coverage-selected legal setups. Published value order breaks ties. Context, thinking and decoding values carry metadata file hashes and source/revision records; the Hermes options export supplies session/subagent evidence. Direct probes use the same flattened wire options as the agent requests.

| Subject | Context values | Thinking values | Decoding values | Setups |
|---|---|---|---|---|
| Laguna-S-2.1 | 82176, 1048576 | off, on | deterministic, published sampling | 6 |
| KAT-Coder-V2.5 | 82189, 262144 | off, on | deterministic, published sampling | 6 |
| Qwen3.8-27B | 86662, 262144 | off, xhigh, medium, low | deterministic, published sampling | 6 |
| Gemma-4-31B | 83966, 262144 | off, on | deterministic, published sampling | 6 |
| Inkling-2-mini | 80912, 1048576 | none, high, minimal, low, medium, xhigh, max | engine default only (unsupported recommendation) | 6 |
| Flash-Next Ollama | 87772, 262144 | none, low, medium, xhigh | deterministic, published sampling | 6 |

All subjects use subagents off only: the isolated Hermes broker does not admit delegation. Session settings stay at their defaults, rather than creating another search axis. Inkling's show metadata publishes no sampling parameters, so no temperature or sampled recommendation is invented for it.

The smaller context is a conservative byte/token fit bound, not a claim of an exact tokenizer-minimum: the larger public large-cell snapshot/prompt, retained request/tool overhead, and fourfold observed output headroom. Exact inputs, byte counts and hashes are retained in the metadata artifact directory's fit evidence. The maximum comes from each model's config/model_info, not an engine runtime context default.

Recorded gate and metadata fixtures exercise discovery, measured baselines, source enforcement, missing-phase rejection, generation-control rejection, two-setup progress totals, and reduced-count rendering. The first launch reached the first measured trial, then exposed a controller fault: completed-result grading compared aggregate tokens with a None bootstrap ceiling. The guard now applies only to finite ceilings; missing usage, unfinished output and finite-cap checks remain unchanged. The original evidence is retained under `tuning-20261129-metadata`; it is not a subject failure. Full suite after the fix: 109 tests passed (`python3 -m unittest discover -s tests -q`).

Tuning remains provisional pending sponsor review. No pilot or scored round is authorized by this record.
