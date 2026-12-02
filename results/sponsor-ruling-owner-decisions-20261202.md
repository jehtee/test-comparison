# Sponsor ruling: owner decisions on the repeat pilot (2026-12-02)

The owner decided on 2026-12-02 (BRIEF.md Ranking and criterion 9 updated; LESSONS.md, Test and runner design):

- **No time limit (owner, revised the same day).** A fixed clock favours fast models regardless of quality. The 100k ceiling is replaced by a runaway backstop of 300k completion tokens, the same for every model (three times the most a passing pilot cell used). A hit is a model failure only when the evidence shows a runaway. Time is reported, and breaks ties only.
- **End on pass.** The runner grades the submission on every change, and a cell ends as a pass when its check passes. When the backstop is hit, the submission is graded as it stands. Reason: six pilot cells (Qwen3.8-27B C9/C11/C12/C14, KAT C15, flash-next C8) had correct code but kept working until the ceiling, because nothing told them the work was done.
- **Repetition is diagnosed and fixed, not killed after 4 repeats.** Check the environment first (a fault there is a test fault: fix it and resume). Otherwise tell the model what it is repeating and what result it keeps getting, and let it go on. After 3 failed recoveries the cell is a model failure.
- **Backstop hits record their reason**: last actions, phase, tokens, repetitions seen, and whether a submission existed and what its check said.
- **Results page** shows each model's actual time per family and its median time per level.
- **Planning ladder unchanged.** Three models at or near P16 in one run is not a fault: criterion 1 replaces a task only when every subject passes it. The three scored runs show whether gemma (16) and inkling/Qwen (15) separate, and a tie is reported as a tie. The earlier "one resize only" rule is withdrawn.
- **gemma C1** stays a model failure; one run, so it doesn't block anything.

Round length without a time limit is measured by the next pilot. If three runs won't fit in about two days, that goes to the owner.

Next pilot, one change (how a cell ends). Pass condition: every new path is shown by an injected test before launch; no cell ends on a token ceiling or on the old 4-repeat kill; every non-pass has a recorded reason; no passing cell comes near the backstop; one run's time is measured and projected to three runs.

## Revised: short check, then the scored round (owner, 2026-12-02)

No full pilot. A short check reruns, under the new rules, the 2026-11-30 pilot's cells that ended in repeated_noop or the 100k ceiling, plus gemma C1. Pass condition: every one of those cells ends by pass-on-check, a model's own end, 3 failed recoveries, or the backstop; each non-pass has its recorded reason; and no test fault is left unfixed. If it passes, the scored round starts: 3 runs, all six subjects plus the two controls. When the first run ends, project the round's length from it and tell the owner if it exceeds about 48 h, without stopping the round.
