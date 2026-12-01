# Sponsor ruling: retune without thinking + greedy (2026-11-30)

Evidence: `retune-no-greedy-thinking-20261130T1714`; `results/step4-status.md` (9676af3).

- **Tuning: passed.** Laguna, Qwen3.8-27B and gemma were reselected from carried trials; none is thinking with temperature 0. 12 new holdouts were run on the real route, with 0 test faults.
- **Laguna holdout-4-planning-large: model failure**, as the record says. A failed holdout doesn't void a setup.
- **Pilot not started: test fault (sponsor's script).** retune-then-pilot.sh assumed `tuning --commit-results` writes `results/setups.json`. It only writes `step4-status.md`, so the frozen file still held the old setups, and the script's guard correctly stopped before the pilot ran.
- **Fix:** Hermes freezes the three new selections into `results/setups.json` (same schema), then launches the repeat pilot. The 12 holdouts ran each changed model through both families end to end with no test faults. They count as the smoke for the setup change (rule 6); the route itself was smoked earlier (sponsor-ruling-resize-smoke).
