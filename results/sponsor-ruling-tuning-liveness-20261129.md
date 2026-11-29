# Sponsor ruling: tuning liveness signal and holdout halt (2026-11-29)

Hermes's last turn stopped blocked: MLX reports completion tokens only after generation, and /metrics is 404, so a live token count isn't available.

- **Use stream bytes, not token counts, as the decode signal.** Any new bytes on the engine's response stream count as progress; they are evidence of liveness only, never a measurement. Speed stays the gate's direct measurement and the runner's post-run usage.
- **A failed holdout doesn't halt tuning.** That model's tuning is marked inconclusive (per DESIGN.md section 4); it is scored with the selected setup, disclosed on the page, and the other models continue. Halting every model breaks criterion 9.
- This is the last change to the stall detector by this route; if it fails again, the sponsor replaces the detector rather than revising it.
