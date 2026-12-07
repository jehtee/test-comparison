# Sponsor ruling: full controls round (controls-full-20261207T1328)

Pass condition not met: the round reported 0 test faults, but all 40 failed C cells are test faults.

- **Planning:** Sonnet 48/48 and Terra 48/48 pass. Accepted.
- **C passes (Sonnet 28, Terra 28):** accepted.
- **Sonnet C, 20 cells, `missing_or_unsafe_submission`: test fault.** In each one the workspace ledger.py differs from the start file, but there's no `collected/` dir. The CLI exited before the broker's end-of-stdin collect, so the grader never saw the model's file. This is the third job on the controls broker (after jobs 32 and 33), so the fix changes the lever: the parent collects from the workspace after the CLI exits, whatever the broker did.
- **Terra C, 20 cells, graded failing: test fault pending cause.** Terra fails 20/21 cells at C4–C10 and passes 18/18 at C11–C16, which is not monotonic. Sonnet's uncollected cells sit in the same band (16 of its 20). Local models pass C4–C10 through Hermes (Laguna: 18/21). A band like this points to the controls path, not the model. These cells don't count until the cause is found.
- Terra's failure records carry no `reason` field. Evidence must state the failing check.

Next: parent-side collection; regrade Sonnet's 20 workspaces as they are on disk; diagnose the C4–C10 band in the controls path.
