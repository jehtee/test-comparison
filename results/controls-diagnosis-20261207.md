# Controls collection repair, offline regrade, and band diagnosis

No model calls were made. The checker (`comparison/coding.py`) is unchanged, SHA-256 `df17804f3c40dd0a14716d2632919644323e711db173250ab6de4bad658e4bc8`.

## Collection and verification

The controls parent now collects after the monitored worker exits, for both subscription routes, before grading. It reconstructs the protected-input baseline from the trusted start and uses the existing Workspace no-follow/inode/protected-file checks. Any broker collection is retained as `broker-collected`; the parent snapshot becomes `collected`. A regression runs the real MCP broker, writes a passing submission, and kills the broker in its collection hook while stdin is still open: the parent still collects and the unchanged checker passes it.

Full suite: `TMPDIR=/Users/sherlock/.hermes/cache/scratch python3 -m unittest discover -s tests -q` — 177 tests, OK.

## Offline Sonnet regrade

Run: `/Users/sherlock/.hermes/artifacts/test-comparison/controls-full-20261207T1328`.

`python3 -m comparison.regrade_controls <run> results/controls-regrade-20261207.json` collects and grades the 20 Sonnet C cells previously marked `missing_or_unsafe_submission`. All 20 received new on-disk grades: 0 pass, 20 raw checker failures. Fourteen fail `C16, boundaries`; the remaining six have their exact checks in the JSON. These are raw unchanged-checker outcomes, not a new sponsor ruling on model versus test fault.

Each trial's classification retains the full original under `previous_classification`, plus the collected source and its SHA-256. The committed JSON puts old and new grades side by side. All 20 collected hashes were verified against the existing workspace ledger.py files; no submission was edited. Existing Terra grades were not recomputed. All 40 current failed classifications, grading summaries, and summary cells now carry the failing checks as `reason`; the JSON includes a failure roster. Original journal events remain historical rather than being rewritten. The summary explicitly leaves acceptance false pending sponsor review, despite raw counts of 152 pass / 40 model_failure / 0 test_fault.

## C6 comparison and cause (diagnosis only)

Terra: controls `trial-0117`, C6 replicate 1, seed 2011106.
Local: scored-20261202T1858 `trial-0021`, TensorFold/Laguna-S-2.1-MLX-4bit, same level/replicate/seed, passed (`pass_on_change`). Paths below are relative to each trial's `bundle/`.

Byte comparisons:

| Input | Identical | SHA-256 |
| --- | --- | --- |
| start/CONTRACT.md | yes | 20bf3d53f2ce010f157df9d7106599b5d6fb502a00b43087c6539b67243e8f8b |
| start/PROMPT.md | yes | bd74ab6da31722609ccb9bec70e4793a95cd5e5c81246b3def90ccf0b0c1f7f0 |
| start/ledger.py | yes | 4617aa42ad152e8c498650639fb2a88827e9b98a07ebe65c6936361a1fa8262d |
| start/test_public.py | yes | c2c65fbf5b09eaa7001f0153186d8cf296001e32b2ceb97a662d594411e0a5fa |
| fixtures.json | yes | 72b52dd13e2c6034374965c07ed4d7d5471c3ed7fbfac345cff08a887c61620d |
| oracle.json | yes | 3be39f801ad625e4a86dcd90364a995bd15ebe9946285def3de4d15a8c0932bf |

The entire start tree and worker.py are byte-identical. Both bundle manifests specify level 6 and clauses C01–C16. Manifests differ only in measured calibration timings/derived timeout and checker SHA: scored `4a23fc8666b4d6acbd0794e50b9a4b2e294370dbdce165302357bfe9d1bf41f1`, controls `df17804f3c40dd0a14716d2632919644323e711db173250ab6de4bad658e4bc8`. Git commit d10e866 shows that checker change only excludes unspecified exception message text from comparison; it does not change fixtures, oracle or positional arguments.

Cause: the hidden checks use the full reserve signature's expiry slot even when the level-specific contract omits that slot. This is a contract/check mismatch shared by the paths, not different materials supplied to Terra.

Evidence:

- `start/CONTRACT.md:4` declares `reserve(resource, reservation, amount, expected=None)`.
- Terra `workspaces/workspace-jgt8d5my/ledger.py:65` implements exactly that declared signature.
- `start/test_public.py:8` only calls `reserve("a", "r", 3)`; it does not expose the extra positional slot.
- `fixtures.json`, case C16, calls `reserve('a', 'r', 2, None, {'a': 0})`, then `reserve('a', 'r', 2, None, {'a': 1})`. The second should return 8 according to oracle.json. Both instead raise `TypeError: reserve() takes from 4 to 5 positional arguments but 6 were given`.
- Actual C16 trace: balance 10, TypeError, TypeError, ValueError, version 1. Expected: balance 10, ValueError, balance 8, ValueError, version 2. `boundaries` trace indices 21 and 22 also expect ValueError but receive TypeError for the extra positional argument. The failing checks are exactly `C16, boundaries`; all 15 other clause checks pass.
- Laguna `collected/ledger.py:65` preserves `reserve(self, resource, reservation, amount, expires=None, expected=None)`, so it accepts the hidden extra slot despite the same published contract. Preserving a compatibility signature passes where implementing the published level-specific signature fails; later expiry levels naturally expose that slot.

No task, public input, oracle, checker, or model submission was repaired as part of this diagnosis. The C4–C10 band remains for sponsor adjudication, not counted as evidence of weaker model ability.
