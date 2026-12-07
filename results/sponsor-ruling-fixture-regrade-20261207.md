# Sponsor ruling: keyword fixtures and offline regrade (job 36, 4c56371)

Pass condition met: suite green (178), the exact-signature test passes at all 16 levels and the broken reference fails, all 384 coding cells in both runs regraded, and the rerun list is given by run, model and cell.

- **Fix:** accepted. Optional hidden arguments are now passed by keyword. Oracle bytes are unchanged.
- **Regrade:** accepted. Passes go from 240 to 295. The C4–C10 band is now monotonic for the controls (Sonnet 21/21, Terra 21/21), which confirms it was the fixture fault. Local passes that moved: inkling +5, Qwen3.8-27B +6, gemma +8.
- **10 cells are test faults and get rerun on the real route with the frozen setups:** Qwen3.8-27B C10:1, gemma C6:1–3, C8:1–2, C9:3, C10:1–3. Their feedback was wrong, so their old outcome doesn't count.
- **Every other cell stands.** That covers 79 model failures.
- No new kind of failure. The LESSONS line on the fixture signature was updated in 4c56371.
