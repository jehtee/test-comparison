# Sponsor ruling: scored launch blocked (2026-12-02)

Job 28 (make the suite green, launch the scored round): the pass condition was not met. No model ran, so there are no runs to classify.
- Suite: met. 151 passed. Only tests changed (761c0aa).
- Launch: not met. comparison/pilot.py has no scored mode: it runs one replicate and has only the smoke and pilot seed bases. Hermes stopped as told. The gap was in the sponsor's job, which asked for a launch that had no entrypoint.

Next: add a scored mode to the existing runner with its own seed base, then launch.
Queue order: run-major (run 1 for every model, then run 2, then run 3), so a complete first ranking exists early. This replaces DESIGN.md's model-major order; the design is updated in the same change.
