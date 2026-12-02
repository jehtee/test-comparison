# Sponsor ruling: owner decisions on the repeat pilot (2026-12-02)

The owner decided on 2026-12-02 (BRIEF.md Ranking and criterion 9 updated; LESSONS.md, Test and runner design):

- **Time, not tokens.** Each run of a level has 15 minutes, the same for every model. The 100k token ceiling is removed: at the fastest measured speed, 15 min is about 62k tokens, so it never binds.
- **End on pass.** The runner grades the submission on every change, and a cell ends as a pass when its check passes. At the 15-minute limit the submission is graded as it stands. Reason: six pilot cells (Qwen3.8-27B C9/C11/C12/C14, KAT C15, flash-next C8) had correct code but kept working until the ceiling, because nothing told them the work was done.
- **Repetition is diagnosed and fixed, not killed after 4 repeats.** Check the environment first (a fault there is a test fault: fix it and resume). Otherwise tell the model what it is repeating and what result it keeps getting, and let it go on. After 3 failed recoveries the cell is a model failure.
- **Timeouts record their reason**: last actions, phase, tokens, repetitions seen, and whether a submission existed and what its check said.
- **Results page** shows each model's actual time per family and its median time per level.
- **Planning ladder unchanged.** Three models at or near P16 in one run is not a fault: criterion 1 replaces a task only when every subject passes it. The three scored runs show whether gemma (16) and inkling/Qwen (15) separate, and a tie is reported as a tie. The earlier "one resize only" rule is withdrawn.
- **gemma C1** stays a model failure; one run, so it doesn't block anything.

Measured on this pilot's data, a 15-min limit projects to about 19 h per run, 57 h per scored round.

Next pilot, one change (how a cell ends). Pass condition: every new path is shown by an injected test before launch; no cell ends on a token ceiling or on the old 4-repeat kill; every non-pass has a recorded reason; no cell runs past 15 min plus grading; one run takes at most 20 h.
