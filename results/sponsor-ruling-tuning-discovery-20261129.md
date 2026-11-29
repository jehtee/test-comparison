# Sponsor ruling: tuning start, manifest discovery (2026-11-29)

**Job:** build the route manifest from discovery and start tuning, or name the subject and field that can't be discovered.

**Result:** met, via the stop branch. Hermes named Laguna-S-2.1 → `options` and launched nothing. No runs, so there's nothing to classify.

**Cause: test fault (design vs code), not a model failure.** This is the third tuning-start failure in a row, so per the guardrails the design is now the question:

- DESIGN §4 already defines the setup space as fixed axes: context (fits the large cell / larger), the thinking modes the model offers, decoding (deterministic / sampled), and subagents (off / on). It also says: "If fewer legal combinations exist, test every combination and publish the reduced count."
- `checked_manifest()` requires exactly six setups. That contradicts §4. My earlier instruction not to loosen it was wrong on this point. Allowing the reduced count §4 already permits is compliance with the design, not loosening.
- The legal values for each axis come from each model's own published metadata: max context and the recommended sampling from its config / generation config, and the thinking modes from its chat template (through the engine's inspection, e.g. `ollama show`, or the model repo's metadata). The subagent values come from Hermes's options. A value taken from these sources is discovered, not hand-picked. The runtime parameter list was the wrong lever.

**Next:** discover the per-axis values from those sources. Make `checked_manifest()` accept 1–6 distinct legal setups, matching §4, and record the count. Then start tuning.
