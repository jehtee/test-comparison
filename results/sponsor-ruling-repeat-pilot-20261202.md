# Sponsor ruling: repeat pilot on retuned setups (2026-12-02)

Evidence: `repeat-pilot-retuned-20261130T1757` (192 cells, all classified; 9 watchdog stops, all `repeated_noop`, judged by the record as model failures).

- **Coding `submission_error: ValueError` (gemma 14 cells, inkling 3): test fault.** `comparison/coding.py` checks each method's signature against the full `OPERATIONS` list (`expires=None, expected=None`, ...), but `contract(level)` hides those parameters below levels 11/6/14. gemma wrote exactly the C1 contract's `reserve(resource, reservation, amount)` and was failed before any fixture ran (trial-0112). Same family as sponsor-ruling-coding-examples: the check required a later level's feature.
- **Other failures: model failures** as recorded (wrong outcomes, generation/iteration limit, repeated no-op).
- **Fix:** derive the checked signature from the same per-level function `contract()` uses, and accept extra trailing parameters that have defaults. Regrade every collected coding submission; no model reruns (grading is deterministic on `collected/`).
- **Pilot pass conditions (sponsor-ruling-pilot-schedule):** failed on two counts that the fix can't change:
  - Planning top level P16 is passed by Qwen3.8-27B, gemma and qwen3.8-flash-next (gemma passed all 16): the planning ladder doesn't reach the top models' ceiling.
  - Measured cell time for one run is 33.6 h; three runs project to about 100 h, against 40 h. Qwen3.8-27B coding alone took 16.4 h.
- Under that ruling there is no second resize, so the next step is the owner's decision.
