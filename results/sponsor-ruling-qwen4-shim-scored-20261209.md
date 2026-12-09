# Sponsor ruling: Qwen4 scored run through the shim (2026-12-09)

Run: `scored-qwen4-shim-20261208`, 96 Qwen4 cells, frozen candidate 3 (shim, think=xhigh, num_ctx 65536), same seeds/checks/300k backstop as scored-20261202T1858.

**Pass condition met.** Every cell classified: 90 pass, 6 model failures, 0 test faults. Zero-thinking cells: none (all 96 have thinking chars > 0).

The runner's own gate (`finished.json passed=false`) tripped on one thing only: trial 0055 (C8 r2, **pass**) has one of four shim requests that errored with an Ollama MLX panic (`metal::malloc Resource limit (499000) exceeded`) after 763,816 thinking chars. Its settings were correct (xhigh, 65536); Hermes's next request completed and the hidden checks passed. Not a test fault and doesn't change any score. The gate's "all requests complete" rule is stricter than the pass condition; no rerun.

## Failed cells

| Cell | Result | Ruling | Covered by |
|---|---|---|---|
| P11 r1 | failed `trace` | model failure | LESSONS: planning failures are the trace table |
| P14 r2 | failed `trace` | model failure | same |
| C13 r1 | runaway backstop, 300k tokens, ~1.11M thinking chars | model failure | sponsor-ruling-qwen4-shim-pilot-20261208.md |
| C11 r2 | runaway backstop, ~1.16M thinking chars | model failure | same |
| C15 r2 | runaway backstop, ~1.09M thinking chars | model failure | same |
| C8 r3 | runaway backstop, ~1.18M thinking chars | model failure | same |

Next, per the owner's note: thinking probe for inkling-2-mini and qwen3.8-flash-next, then an owner question. FINDINGS.md is updated after that.
