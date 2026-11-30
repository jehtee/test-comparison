# Sponsor ruling: step 5 pilot smoke (2026-11-30)

Run: `pilot-smoke-20261130-frozen`, inkling-2-mini at its frozen setup, P1 and C1 on the real Adlerbot route.

## Previous job's pass condition

Met. `results/setups.json` lists 6 models with their setup, status and tokens/s. The suite is green (122 tests), 797c2e9 is committed, and the smoke runner ran to the end with no test fault.

## Trials

- **P1:1 pass.**
- **C1:1 model failure (stands).** It hit the fixed 100k ceiling (ruling tuning-ceiling-20261129: a hit is a runaway). The evidence is in `trial-0001/worker-result.json`. Two requests used 50,823 and 46,168 completion tokens, but only 19 and 13 tokens reached the stream. Their wall times (757 s and 673 s) match real decoding at inkling's measured 59.6 tok/s. The request dump shows `reasoning_effort: minimal` was sent. So the frozen setup was applied, and the model generated about 97k hidden reasoning tokens to make one read call and one write. That is not caused by the test.

## Next

The smoke run had no test faults, so the full pilot (DESIGN step 3) may start.
