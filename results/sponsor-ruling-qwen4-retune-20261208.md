# Sponsor ruling: Qwen4 shim retune (owner decision step 2)

Evidence: `~/.hermes/artifacts/test-comparison/tuning-qwen4-shim-20261208/` (finished.json, thinking-totals.json, ps-after.json).

**Pass condition met**, except the freeze, which the job deferred to the next turn.

- Tuning completed; 6 candidates, 0 test faults. Selected candidate 3 (think=xhigh, num_ctx 65536, temp 1.0, top_p 0.95); its 4 holdouts all pass.
- Thinking characters on tuning tasks: c1 low 17,244; c2 high 22,383; c3 xhigh 19,867; c5 low 20,568; c0/c4 false 0. Every think≠false candidate engaged.
- setups.json unchanged; /api/ps shows context_length 65536.

Failed runs: search-0 and search-4 (think=false) planning-small and planning-large. Failed named checks `chain_adjacency`/`chain_terminal`: the plan violates the contract, so these are **model failures**. All thinking candidates passed every cell.

Next: Hermes freezes Qwen4 alone (shim route, think=xhigh, num_ctx 65536), then runs a smoke on the real route through the shim (owner step 3 needs a clean smoke first).
