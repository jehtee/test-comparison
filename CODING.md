# C: synthetic event-ledger build and checker

`comparison/coding.py` implements `coding-v2-resize1`, the DESIGN.md §2 C ladder and
C-specific §3 build/check gate. Python standard library only. This command does
not call any model, inference host, reference agent, pilot, tuning or scoring job.

The one authorized resize supplies implementation scaffolding with cumulative
`_missing` semantic sites (6 at C1 through 28 at C16), instead of blank public
methods. Each task is independent. All original operations, cumulative clauses,
oracle cases and clause-specific broken solutions remain. Contracts are scoped
to the current rung; later optional parameters appear only when introduced.
See results/ladder-resize-20261130.md for inputs and projection assumptions.

## Build/check gate

```sh
python3 -m comparison.coding --validate /ABSOLUTE/EXTERNAL/NEW/DIRECTORY
python3 -m unittest discover -s tests -v
```

The destination must not already exist and must be outside this repository,
regardless of current directory. A changed generator, checker or reference
invalidates old bundles: regenerate and revalidate rather than editing evidence.
This is unscored synthetic build validation, not measured subject performance.

| Rung | Public operations | Cumulative clauses |
|---|---:|---:|
| C1 | 3 | 6 |
| C2 | 3 | 8 |
| C3 | 4 | 10 |
| C4 | 5 | 12 |
| C5 | 6 | 14 |
| C6 | 7 | 16 |
| C7 | 7 | 18 |
| C8 | 8 | 20 |
| C9 | 9 | 22 |
| C10 | 10 | 24 |
| C11 | 10 | 26 |
| C12 | 10 | 28 |
| C13 | 10 | 30 |
| C14 | 10 | 32 |
| C15 | 10 | 34 |
| C16 | 10 | 36 |

Clause IDs C01–C36 are stable cumulative semantic requirements. There are 336
rung/clause mutant obligations. Each has its own explicit labelled witness and
source mutation; rejection by an unrelated test alone does not satisfy the gate.

## Frozen API and independent starting states

`OPERATIONS`, `CLAUSES`, and `CONTRACT_RULES` are the versioned contract source.
Every generated `start/CONTRACT.md` lists that rung's exact method signatures,
clause IDs, errors, portable snapshot schema, return values and examples.
Each independent `start/` contains `ledger.py`, `__init__.py`, `test_public.py`,
`CONTRACT.md`, `PROMPT.md` and `task.json`. It never consumes a lower-rung answer.
`task.json` records protected input hashes. `ledger.py` is the only collected code.

Ledger() has no arguments. The operation introductions are create/reserve/release
(C1), batch (C3), apply (C4), cancel (C5), version (C6), snapshot (C8), restore
(C9), transfer (C10). Logical advance is an event through apply/batch, **not** an
11th public method. Optional future features must be None before introduction.

Important explicit choices: exact unbounded integers exclude bool/float; names
are nonempty strings; semantic rejections are ValueError('invalid'); direct
wrong-arity binding may raise TypeError. Reservation IDs cannot be reused.
Ordering is stable ascending (order, key), not event-ID sorting. Snapshot
validation is structural, not proof of legal provenance. `version(name, at)`
reads historical **available balance**, while `version(name)` reads the version.
Snapshots include balances, versions, reservations, time, revision, history and
idempotence cache. Restore replaces all of them. Event equality is type-sensitive
JSON equality; a cached retry returns its original detached result after expiry.

The reference and every clause mutant are built by copying that exact start tree,
then replacing only ledger.py. Their build records retain the starting-tree hash,
submitted-code hash and the sole changed path. References are generated from
`comparison/ledger.py`; the independent Oracle never imports or calls that code.

## Trusted checking and retained evidence

The parent verifies fixtures/oracle/worker hashes plus checker, reference-template
and starting-tree hashes. Each grading call loads only ledger.py in a new Python
`-I -S` child (isolated imports; no user site packages), validates declared API
parameter names/defaults/kinds (annotations are allowed), runs the frozen cases,
and compares type-sensitive JSON traces with the precomputed oracle in the
parent. Submitted tests are not imported or used to decide correctness.

Cases include every clause witness, explicit malformed/boundary cases and four
seeded mixed-operation sequences per rung. Oracle invariants are checked after
every oracle operation, including rejections and nested operations, at all rungs;
visible expected snapshots are independently revalidated as well. Snapshots in
candidate traces are checked by exact oracle comparison, not candidate validators.
Public examples additionally run against every built reference.

Three fresh reference-checker workloads calibrate each timeout:
`20 * max(samples) + 5 * median(samples)`. The calibration's 120-second watchdog
is a build-fault guard, not a subject response budget. Calibration must agree
with the oracle before a bundle is usable. No subject timing determines limits.

`validation.json` retains per-rung clause→test→mutant coverage, target detection,
reference/rejection outcomes, public-test status and fault-injection outcomes.
Each rung also retains the exact start/reference/mutant trees, manifests,
fixtures, immutable-oracle data, calibration stdout/stderr/results, build hashes
and grading stdout/stderr/results. `hashes.json` inventories those files, including
CLI `command-output.txt`; its own hash must be recorded by the evidence consumer.
Missing/empty/malformed code and untouched skeletons must be model failures.
Grader crashes, corrupt trusted inputs and invalid worker protocols are test faults.
All faults block this gate. Timeout attribution remains subject to sponsor review
of runner health; test faults never count against a model.

## Runner integration

```python
from pathlib import Path
from comparison.coding import generate, collect_submission, grade

bundle = Path('/external/trusted/C08')  # new directory; never subject-visible
manifest = generate(8, bundle, seed=23017)
# Runner copies bundle/start to a new isolated subject workspace, edits ledger.py,
# terminates the actor, then collects into a separate new directory:
collected = collect_submission('/isolated/workspace', bundle, '/external/collected')
if collected['class'] == 'collected':
    result = grade(collected['submission'], 8, bundle)
```

`generate(level, destination, seed=23017)` returns the manifest. `grade(submission,
level, bundle)` returns `class` pass/model_failure/test_fault, evidence and, for
executed traces, `failed_tests`, `clause_results`, `passed_clauses`. Import/API
failures have a reason instead. `collect_submission` rejects symlinks and copies
only regular ledger.py; changed protected inputs are held as test_fault for
attribution, never silently accepted. `validate(destination)` runs all 16 gates.

**A fresh Python process is not an OS security sandbox.** The shared runner must
provide process/filesystem/network containment, hide trusted bundles/oracle and
other artifacts from actors and submitted code, protect inputs, stop the actor
before collection, and enforce process-tree/resource limits. This component does
not claim that real-path runner gate, initial subject gates, telemetry, tuning,
pilot or scored-instance readiness. No subject inference is authorized by a
successful C build gate alone; all other checker validation must finish first.
