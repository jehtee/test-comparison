# Sponsor ruling: thinking mode with greedy decoding (2026-11-30)

Laguna's frozen setup is thinking on with temperature 0. In tuning, the same setup passed every coding cell, small and large (1.7k–5k tokens), and passed C1 once in the 14:18 check run. On the pilot's C1–C3 it looped: in trial-0016 it wrote "Alright, I'm writing the code now" 249 times without writing code. Model makers' published guidance warns against greedy decoding in thinking mode because it causes endless repetition. Tuning didn't see this because its tasks are deliberately disjoint from the scored generators. gemma-4-31b's frozen setup has the same pairing.

Ruling:
- **Setup fault, not model failure.** The candidate space allowed a pairing that the published guidance rules out. The rule applies to every model, not just the one where it showed up: thinking-on candidates use the model's published recommended sampling (its generation config), never temperature 0. Candidates with thinking off keep both sampling options.
- When the current pilot ends: retune only the models whose frozen setup pairs thinking with temperature 0 (Laguna, gemma-4-31b), over the corrected candidates with the same cells and holdouts. Then rerun those two models' pilot rows. The other models' pilot data stands.
- Laguna's pilot coding cells so far are void, not model failures. This supersedes the model-failure addendum in sponsor-note.md.
