# Sponsor ruling: pilot schedule projection (2026-11-30)

Measured pilot cell times, Laguna (45 tokens/s, one of the faster models), planning run 1: levels 1–7 took 2.3, 2.6, 3.6, 4.4, 7.2, 6.5, 17.5 min, rising with level. Projected over 16 levels × 2 families × 3 runs × 6 models, with slower models scaled by their gate speed, the pilot alone needs well over a week of serial Adlerbot time, and the scored round as long again. Criterion 10 requires a round in about two days, so the schedule projection fails now. Running the full pilot to learn that would waste days.

Ruling:
- The pilot runs until 08:00 on 2026-11-30 to measure the upper levels (Laguna's run 1), and is then stopped. Stopping it is the sponsor's decision, not a fault.
- This uses the design's ONE allowed ladder resize (DESIGN.md: "If calibration or the schedule projection fails, allow ONE ladder resize"). Requirement: the projected scored round (6 local models × 2 families × 16 levels × 3 runs, serial on Adlerbot, each model's time scaled from measured tokens per level and its gate tokens/s) fits in 40 hours. Keep 16 levels and the difficulty ordering. Shrink the workload per level using the measured token counts. Levels 1–2 must stay passable by every model.
- The repeated pilot on fresh seeds uses one run per model and family, not three: it calibrates and checks the schedule. Its pass conditions are: level 1 passed by every model, at least two distinct local scores per family, no local top-level pass, and a measured projection of 40 h or less. Three runs stay for the scored round (criterion 7).
- If the resized pilot still fails, stop for the owner. There is no second resize.
