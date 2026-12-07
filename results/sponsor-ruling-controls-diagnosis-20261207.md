# Sponsor ruling: controls collection, Sonnet regrade, C4–C10 diagnosis (job 35, eaf7726)

Pass condition met: suite green (177), the 20 Sonnet cells regraded from disk, cause stated with byte-level evidence, and every failure carries a reason.

- **Collection fix:** accepted.
- **C4–C10 band: test fault in the coding checker, not the controls path.** The hidden fixtures call `reserve('a','r',2,None,{...})` with an expiry positional slot that the C4–C10 contracts don't declare. A model that writes exactly the published signature gets a TypeError on `C16` and `boundaries`. This breaks LESSONS "a check grades only what the contract states". The earlier signature fix covered the API check but not the fixture calls.
- **The scored local round is affected too.** Its fixtures are byte-identical. Laguna passed only because it kept the full signature. The local C4–C10 failures are non-monotonic in the same way Terra's are: Qwen3.8-27B 7 fail at C4–C10 but 16/18 pass at C11–C16, KAT 10 vs 8/18, gemma 17 fail. Local coding results at C4–C10 don't count until regraded.
- **Sonnet's 20 regraded cells:** the 14 that fail `C16, boundaries` match this fault. All 20 get regraded with the fixed checker, along with every other cell.
- **Fix (third job on this checker, so the simplest mechanism):** hidden fixtures pass every optional argument by keyword. That way any signature that implements the level's contract is accepted, whatever its positional order. No change to the oracle.
- **Regrade rule:** a failed cell becomes a pass at its earliest kept submission that passes the fixed checker. A failed cell that still fails, and whose old failures include the expiry-slot TypeError, is a test fault and gets rerun, because its feedback was wrong. All other cells stand.
