# Sponsor ruling: controls smoke — 2026-12-07

Job: controls smoke run (job 31), run `controls-smoke-20261207T044758`.

**Pass condition not met.** No cell ran.

- The detached runner exited at startup: `controls.py: error: unrecognized arguments: --root`. `main()` takes the run root as a positional argument; the launch used `--root <dir>` (as `results/controls-smoke-setup-20261207.md` also records). The journal holds only the queue event; no trial has an identity, cell-end or classification.
- Ruling: **test fault** (launch invocation), counts against no model. The 171-test suite and the preflight probes did not exercise the launch command itself, and the turn ended without checking that the process survived its start.
- Correction from the sponsor's own job 31: it set a 100,000-token ceiling for controls. The brief requires one backstop for every model, and the subjects' backstop is 300,000 (LESSONS, "No fixed time limit"). Controls use the runner's 300,000 constant.

Next: relaunch the same 4-cell smoke with the positional root, confirm once that the runner is alive and has started a cell, then end the turn.
