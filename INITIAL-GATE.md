Initial gate report — November 28, 2026

Gate complete: Laguna-S-2.1, KAT-Coder-V2.5, Qwen3.8-27B, gemma-4-31b,
inkling-2-mini and Qwen3.8-Flash-Next are admitted. Flash passed on Ollama as
qwen3.8-flash-next:125b-mlx at 36.5 tokens/s. Mistral-Small-4 (five incorrect
reversals) and Devstral (unexecuted textual write) are out for model failure.
These sponsor/owner rulings supersede the earlier open-fault classifications;
see results/sponsor-ruling-gate-20261128.md and results/gate-verdicts.json.

Measurement and evidence

The in-job speed route and engine-log fallback were replaced with three direct-host streamed
OpenAI-compatible completions per subject: no tools, at least 512 output tokens
requested, max_tokens=768, streamed server usage. All 24 valid responses report
768 completion tokens. The rate is (server completion_tokens - 1) divided by
the first-to-last meaningful content/reasoning receive interval, excluding
loading/prefill. Usage-only and finish-only chunks do not define endpoints.
The gate uses the median of exactly three valid samples and the 15 tokens/s floor.

E: /Users/sherlock/.hermes/artifacts/test-comparison/initial-gate-20261128T112302Z-direct

Each subject directory retains requests, SSE, timings, usage, job events,
worker results and workspace evidence. Final verdicts are in gate-verdicts.json;
the earlier initial-gate JSON retains measurements, not final attribution.

Earlier invalid batches remain evidence only, not measurements or exclusions:
A: /Users/sherlock/.hermes/artifacts/test-comparison/initial-gate-20261128T104000Z
B: /Users/sherlock/.hermes/artifacts/test-comparison/initial-gate-20261128T110403Z

Results

Rates below are rounded to three decimals; machine-readable results retain full
precision. Job counts are transformations accepted, not worker exit status.

Subject | Job | Three rates (tokens/s) | Median | Verdict | Evidence
TensorFold/Laguna-S-2.1-MLX-4bit | 3/3 | 45.366, 45.383, 45.334 | 45.366 | in | E/01
mlx-community/Devstral-Small-2-24B-Instruct-2512-4bit | 0/3 | 23.867, 22.709, 23.182 | 23.182 | out: model failure | E/02
mlx-community/KAT-Coder-V2.5-Dev-OptiQ-4bit | 3/3 | 65.743, 66.840, 66.613 | 66.613 | in | E/03
mlx-community/Mistral-Small-4-119B-2603-4bit | 0/3 | 58.814, 58.631, 58.665 | 58.665 | out: model failure | E/04
mlx-community/Qwen3.8-27B-4bit | 3/3 | 20.659, 21.105, 21.221 | 21.105 | in | E/05
qwen3.8-flash-next:125b-mlx | passed | see final ruling | 36.5 | in (Ollama) | results/gate-verdicts.json
mlx-community/gemma-4-31b-it-4bit | 3/3 | 18.075, 17.997, 17.905 | 17.997 | in | E/07
inkling-2-mini | 3/3 | 55.368, 52.706, 59.914 | 55.368 | in | E/09

Next stage

Step 4 tunes the six admitted subjects; there are no Sol reference runs.
Ceilings use subjects' completed tuning usage with the fourfold rule; ceiling
hits require sponsor review. Sonnet and Terra are untuned default controls in
scoring, unranked and nongating. comparison/page.py is the sole page, served
externally at http://192.168.50.100:18080/. Notices append to the existing board
spool for its external relay; no LAN server or scaffolding changes are required.
