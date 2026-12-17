# Sponsor ruling: shim reruns published (2026-12-16)

Job: publish the three shim reruns next to scored-20261202T1858 (cbbccdb).

**Pass condition met.** Totals in `round-summary-shim-reruns-20261216.md` match the rulings (Qwen4 90/6, inkling 84/12, flash 87/9, 0 test faults). Controls and other models carry the same scores as the original summary. Old rows are kept, labelled "thinking not engaged", and not ranked. Tests pass (256).

**Reading note, not a fault:** the publisher groups by chaining overlaps. In coding, inkling and flash (spreads 3 and 4) overlap both ends, so all seven models land in one group, and the speed-only "Rank" column puts KAT (9 median) second. Pairwise gaps still clear both spreads: Qwen4 and Qwen3.8-27B (15) are above Laguna, gemma and KAT (9–10). FINDINGS.md reports these pairwise gaps and doesn't use the coding Rank column.

No failed runs to rule on in this step. This was the owner decision's last step: FINDINGS.md has been updated and the sponsor note is closed.
