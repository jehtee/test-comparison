# Findings: scored-20261202T1858

Source: `results/round-summary-scored-20261202T1858.md` (script-generated) and the round page. Score = levels passed out of 16, three runs per task per model. A gap counts only if it is larger than both models' spreads (criterion 7); inside a group, order is by speed only.

## Planning

1. **Top group:** inkling-2-mini (16, 16, 14), Qwen3.8-27B (15, 13, 16), gemma-4-31b (16, 16, 16). Not separable: the gaps are inside the spreads.
2. **Bottom group:** Qwen4 (7, 8, 10), KAT-Coder-V2.5 (11, 10, 9), Laguna-S-2.1 (11, 8, 9), Qwen3.8-Flash-Next (8, 8, 9). Not separable either.

Every top-group model beats every bottom-group model by more than either spread.

## Coding

1. **Top:** Qwen4 (15, 15, 15) and Qwen3.8-27B (15, 16, 15). Not separable.
2. **Then:** Qwen3.8-Flash-Next (14, 13, 13). It is clearly below the top two and clearly above the rest.
3. **Bottom group:** inkling-2-mini (12, 11, 11), Laguna-S-2.1 (10, 10, 12), gemma-4-31b (10, 10, 11), KAT-Coder-V2.5 (11, 8, 9). Not separable.

## The two kinds of work rank the models differently

- **Qwen3.8-27B** is the only model in the top group for both.
- **gemma-4-31b** and **inkling-2-mini** lead planning but are in the bottom coding group.
- **Qwen4** and **Qwen3.8-Flash-Next** are reversed: strong at coding, bottom at planning.
- No single ranking is given, as the brief requires.

## Limits

- **Planning ladder ceiling:** three local models and both controls reach 16/16 on planning. The ladder can't separate the top, so the order inside the top planning group is unknown, not just a tie.
- **Excluded at the gate (owner decision 2026-11-28):** Devstral-Small-2 sent its write call as plain text, so it never ran. Mistral-Small-4 got the list reversal wrong all 5 times. They have no scores.
- **Controls (unranked):** Sonnet scored 16/16/16 on planning and 14/15/15 on coding. Terra scored 16/16/16 on both. In coding, Qwen4 and Qwen3.8-27B score with Sonnet.
- **Speed (tok/s)**, used only to order models inside a group: Qwen4 75.1, KAT 66.6, inkling 55.4, Laguna 45.4, Flash-Next 36.5, Qwen3.8-27B 21.1, gemma 18.0.
- **Practical pick:** Qwen3.8-27B is the only model at the top of both kinds of work, but it is the second slowest. For coding alone, Qwen4 scores the same and runs at 3.5× its speed.
