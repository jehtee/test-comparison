# Design: local-model agentic comparison

Status: proposed for sponsor review; step 1 only. Nothing in this document
asserts that a host, model, checker, or runtime has been tested. No scored run
may begin until the sponsor approves this design and the later gates pass.

## 1. Scope, authority, and open facts

The builder is the owner-selected GPT-6.1-Sol (openai-codex), not a subject.
Claude reviews the design, every failed attempt, and the results; Hermes builds
and executes. Controls never gate entry or enter the local ranking.

Use exactly these subject identifiers and engines from BRIEF.md:

| Subject | Engine |
| --- | --- |
| TensorFold/Laguna-S-2.1-MLX-4bit | MLX |
| mlx-community/Devstral-Small-2-24B-Instruct-2512-4bit | MLX |
| mlx-community/KAT-Coder-V2.5-Dev-OptiQ-4bit | MLX |
| mlx-community/Mistral-Small-4-119B-2603-4bit | MLX |
| mlx-community/Qwen3.8-27B-4bit | MLX |
| mlx-community/Qwen3.8-Flash-Next-4bit | MLX |
| mlx-community/gemma-4-31b-it-4bit | MLX |
| mlx-community/gpt-oss-120b-MXFP4-Q8 | MLX |
| inkling-2-mini | Ollama |

Implementation must discover routes, exact model identities, loading controls,
authentication, telemetry, and supported Hermes interfaces; never substitute
models or invent settings. The inference host only serves models; install/store
nothing there. Resolve Sonnet/Terra aliases, access, and cost authorization;
unavailable controls remain disclosed and incomplete, not local entry gates.

All fixtures, names, organizations, and requirements are synthetic and newly
created here. Do not import previous harnesses, tasks, rounds, or results.

## 2. Task families and fixed difficulty ladders

Two families measure planning and code writing separately. Claims are limited
to these synthetic families, not all possible planning or programming work.
Each level is a separate task with its own immutable starting snapshot, prompt,
manifest, seed, expected witness, and checker version. All levels are attempted
regardless of earlier failures. No artifacts or conversation cross tasks.

### P: plan a constrained synthetic workflow

Input: a prose specification plus JSON facts describing jobs, durations,
prerequisites, worker capabilities, availability windows, and a finite horizon.
Output: plan.json containing ordered job assignments, worker IDs, start times,
and the requested requirement-to-assignment trace table. Integer time only.
P measures direct constraint integration, resource allocation, and construction
of a concrete plan from a spec, without delegating the reasoning to a program.
C instead measures implementing reusable behavior that works on unseen inputs.
For P, Hermes exposes only input reading and declarative plan/trace editing:
no shell, interpreter, code execution, solver, network, or executable artifacts.
Subagents inherit these restrictions. The runner tests the tool allowlist and
rejects executable output; the checker reads plan.json as data, never executes
it. This intentionally measures tool-restricted planning, not solver-building.

| Level | Jobs / workers / slots | Required interactions (cumulative) |
| --- | --- | --- |
| P1 | 4 / 2 / 12 | durations, precedence, worker eligibility |
| P2 | 6 / 2 / 16 | more interacting precedence chains |
| P3 | 8 / 3 / 20 | availability windows |
| P4 | 10 / 3 / 24 | shared-resource capacity |
| P5 | 12 / 3 / 28 | release times |
| P6 | 14 / 3 / 32 | deadlines |
| P7 | 16 / 4 / 36 | conditional job selection |
| P8 | 18 / 4 / 40 | cross-job exclusions |
| P9 | 20 / 4 / 44 | stated cost ceiling |
| P10 | 22 / 4 / 48 | tighter window/resource coupling |
| P11 | 24 / 4 / 52 | denser prerequisite coupling |
| P12 | 25 / 4 / 56 | more conditional/exclusion interactions |
| P13 | 26 / 4 / 60 | tighter cost/window coupling |
| P14 | 28 / 4 / 64 | dense mixed constraints |
| P15 | 30 / 4 / 68 | less slack in mixed constraints |
| P16 | 32 / 4 / 72 | compact upper anchor: tightly coupled constraints |

The working hypothesis is that subjects separate at 12–30 jobs, not hundreds.
Freeze numeric densities and slack per rung; counts alone are not difficulty.
P16 must exceed the best local subject in the pilot without bulk expansion.

Every instance has a constructive feasible witness. Conditional selection uses
an explicit finite truth table, not interpretation of vague prose. The check
verifies schema, all required jobs and only permitted jobs, eligibility,
precedence, time bounds, resource occupancy, selection/exclusion rules, cost,
and complete correct requirement trace entries. Alternate valid plans pass;
there is no subjective quality score or exact-match preference for the witness.
A separately implemented witness validator confirms generated instances are
consistent with the prose and machine-readable rules.

### C: implement a synthetic event-ledger library

Input: a small Python package skeleton, a precise API contract, examples, and
public tests. Output: working package code. The package processes synthetic
resource reservations; no network, database, real organizations, or dependencies
outside the pinned local environment are required. Each level starts from its
own skeleton, not the model's previous answer.

| Level | Public operations / contract clauses | Required interactions (cumulative) |
| --- | --- | --- |
| C1 | 3 / 6 | create, reserve, release; exact integer balances |
| C2 | 3 / 8 | boundary/error behavior and no mutation on rejection |
| C3 | 4 / 10 | atomic batches |
| C4 | 5 / 12 | duplicate-event idempotence |
| C5 | 6 / 14 | cancellation |
| C6 | 7 / 16 | version checks |
| C7 | 7 / 18 | deterministic ordering of conflicting events |
| C8 | 8 / 20 | snapshot validation and isolation |
| C9 | 9 / 22 | restore and replay equivalence |
| C10 | 10 / 24 | multi-resource atomic transfers |
| C11 | 10 / 26 | expiring reservations and logical time |
| C12 | 10 / 28 | time advancement interacting with replay/cancellation |
| C13 | 10 / 30 | nested batches and rollback |
| C14 | 10 / 32 | historical reads across restore/version boundaries |
| C15 | 10 / 34 | interacting histories, expiry, batches, and idempotence |
| C16 | 10 / 36 | compact upper anchor: dense cross-operation interactions |

Expected separation is at 14–34 clauses; later rungs add interactions rather
than API bulk. Pilot evidence must place C16 above the best local subject.
Every operation and clause is explicit in the frozen API contract.

Freeze exact function signatures, error behavior, clause IDs, and public
examples before tuning; freeze scored fixtures after calibration. Hidden tests
may not impose unstated requirements.
The independent checker imports the submitted package in a fresh process and
checks contract examples, boundary cases, seeded generated event sequences,
state invariants, and differential results against an immutable reference.
Timeouts for checker execution are calibrated on reference workloads, not
arbitrary model response clocks. Submitted tests cannot replace grading tests.

### Difficulty calibration and non-discrimination

Execution order is fixed:

1. Build generators, references, checkers, and isolated pilot/tuning seed sets;
   pass checker validation, then every subject through section 3's initial gate
   before any reference run, probe, or tuning.
2. Measure reference usage and run disjoint tuning, including holdouts; freeze
   one setup per model. No scored instances exist in subject-visible storage.
3. Pilot with frozen setups and disjoint seeds; publish all exposure/results.
   In each family require P1/C1 passed by every eligible local subject in at
   least two of three replicates, at least two distinct local median scores,
   and no local top-rung passes. Controls do not set these conditions.
   If calibration or the schedule projection fails, allow ONE ladder resize,
   revalidate checks/references, and repeat on fresh pilot seeds with unchanged
   setups. If either still fails, stop and bring the evidence to the sponsor;
   no further resize, seed retry, or automatic calibration restart. Sponsor
   approval is required before freezing the calibrated ladder.
4. Freeze scored instances from a reserved, unexposed seed set, validate their
   witnesses/checks, derive final usage ceilings, and pass the measured schedule
   admission gate. Then score in fresh sessions.

Only generator/contracts freeze before tuning; tuning schemas/algorithms are
disjoint. Pilot feedback never enters subject memory or setup selection. A
post-pilot setup change requires stopping for sponsor revision, not restarting
the loop. Unanimous scored family outcomes invalidate its ranking; replace
that family in a later round, never in place. Mark unanimous rungs as anchors.

## 3. Check validation and entry gates

Build references and mutants from each level's exact starting snapshot, not a
different completed repository. Checks must accept the reference and a distinct
valid planning witness; reject a missing, empty or incomplete plan.json for P,
the untouched skeleton for C, and mutants for every graded clause. Examples:
overlapping workers, missing prerequisite, wrong conditional selection, cost
overflow; partial batch mutation, duplicate application, wrong cancellation/
version rule and inconsistent restore/replay. Include malformed/missing output
and grader crashes: a grader crash is a test fault, never a wrong answer.

Keep clause-to-test-to-mutant coverage, actual validation output, fixture and
checker hashes, and independent oracle cross-check results. The sponsor reviews
ambiguous requirements and failed validation. Any changed task/check/reference
invalidates its gate and every scored result affected by that change.

Directly after build/check validation, before any reference run, probe or tuning,
every subject takes one initial gate at its recorded engine/Hermes defaults:
load through its declared engine, read a fixture, write a specified JSON
transformation in a trivial real-path Hermes job, and check the result. Exercise
the actual launcher, tools, workspace, route, collector, grader and notifier.
While each subject remains loaded, separately request exactly three direct-host
OpenAI-compatible plain streamed chat completions with no tools, each asking for
at least 512 output tokens (768-token cap). These initial speed probes are part
of the entry gate, not tuning or ladder probes. Retain request JSON, raw SSE,
monotonic receive timestamps and server usage. For each complete response use
(server completion_tokens - 1) / (last token time - first token time), excluding
loading and prefill. Use the median of exactly three defensible samples; never
select a subset or use character estimates. A short response, missing usage or
buffered/nonmeasurable interval is an explicit open test fault, not an invented
rate. Job streams and engine-log markers are not speed measurement routes.
Confirm inferctl engine/model/PID identity before and after every subject.
Continue the full roster despite subject failures; do not begin tuning/scoring.
For ambiguous Devstral/Mistral textual calls, only pre-parser raw engine token
evidence can distinguish a generated-but-stripped [TOOL_CALLS] marker (test fault)
from a never-generated marker (model failure). If unavailable, attribution stays
test fault still open; post-parser text alone cannot justify exclusion.
Below 15 tokens/s or unable to complete the job for a non-test-fault reason:
exclude with evidence and sponsor-reviewed attribution; spend nothing further
on that subject. Fix test faults and rerun the gate, never penalize the model.
Accessible controls take the real-path gate but are exempt from the speed floor.
Report scored-run decode throughput and full wall time separately.

## 4. Per-model tuning, separate from scoring

Use a disjoint synthetic tuning corpus with different schemas, algorithms,
seeds, identifiers, and prompts; no scored fixtures or checker feedback enters
setup selection. Include both planning and coding jobs, and short and longer
contexts. Reserve unseen tuning holdouts. References and mutants gate these
checks too. Tuning outcomes are not comparison results.

Discover context, thinking/budgets, sampling, Hermes tool/session limits and
subagent options per engine/model; record unsupported controls. Choose six legal
combinations maximizing option-value and pairwise coverage: context fit/larger,
available thinking modes, deterministic/sampled decoding and subagents off/on;
break coverage ties by published fixed option order, not trial outcomes.
Subagents use the same subject and aggregate budget, never a frontier helper.
Retain all trials; select by checks then speed, confirm on holdouts, and freeze
one setup per model before scoring. Claim only best observed within this search,
not global optimality. Apply the same procedure to accessible controls.

Tuning allocation is six candidate setups, each tried on all four cells:
planning-small, planning-large, coding-small, coding-large. Small cells match
rungs 2–4 in workload; large cells match rungs 12–15 in workload and exercise
long contexts and mixed constraints under the same family tool restrictions.
Their schemas/algorithms remain disjoint from the scored generators. This is 24
complete trials per model, followed by four unseen holdout trials for the
selected setup, one per cell. Use matched fixtures across candidates; no early
elimination before a candidate completes all four. Measure median decode rate
for each candidate: below 15 tokens/s is ineligible (controls exempt), so the
frozen setup's speed is known before scoring. If fewer legal combinations
exist, test every combination and publish the reduced count. A failed holdout
makes tuning inconclusive; no picking another setup using holdout feedback.

The common per-model tuning allocation is 7 × (Bps + Bpl + Bcs + Bcl): six
four-cell candidates plus holdouts, using section 8's measured cell allowances.
Thinking/subagents count; reference/probe costs are separate. Publish numeric
allowances and extensions before use. Raise them for larger observed usage;
never borrow later trials' coverage for an earlier candidate. If resources
cannot cover tuning, stop for design revision, not an under-tuned winner.
Never retune from scored outcomes.
Record engine/model revision, template, context, thinking, sampling, seeds,
tool permissions, concurrency, and every budget.

## 5. Runner, progress, and evidence

Run workspaces live outside tracked material in a configured local artifact
root, never on the inference host or in another project's repository. Create a
fresh workspace/session per attempt from a hashed snapshot. Give the subject
only its inputs and public tests. Keep references, hidden checks, other runs,
credentials, and runner code inaccessible. Grade a copied submission using a
trusted external checker; reject path escapes and altered protected inputs.
Turn off cross-run memory/caches that expose answers. Test this isolation.

A persisted queue records round, model, family, level, replicate, setup hash,
and attempt ID. Exactly three valid replicates are required for each task and
model; each traverses all levels independently. Publish a fixed order: subjects
in the table's order, then controls; within each model, replicates 1–3, each
running P1–P16 then C1–C16. One local model serves at a time; no overlapping
tuning and scoring. Controls use the same inputs, checks, and task budgets,
with provider differences disclosed.

State machine: queued -> loading -> ready -> running -> grading -> provisional
outcome -> sponsor-reviewed final outcome. Durably journal transitions and all
results-page data (section 7), including progress, setups and telemetry. Resume
only from journaled boundaries, never count an interrupted partial attempt as
an extra replicate or pick the best retry. A model failure proceeds to the next
queued job. Infrastructure faults pause only the affected route, continue
unaffected jobs, and emit an alert. Unresolved faults leave a visibly incomplete
round, not an invented ranking.

Track load/request transitions, prefill/decode counters, completed tools, changed
artifacts and checks. Calibrate inactivity windows per route/phase from measured
baselines with published safety margins; heartbeats alone never reset them.
Detect stopped counters, hung tools and repeated no-op/failing tool cycles;
probe route health, cancel the process tree, preserve evidence and continue.
Test with injected hangs/loops. When tokens keep streaming but nothing else
advances, generation continues only to its generation ceiling; a ceiling hit
goes to sponsor review under section 8, not automatic failure. No fixed wall
clock stops a normally progressing run.

Persist raw prompts, complete Hermes messages/tool events, errors, stream usage,
settings, seeds, model identity, timestamps, workspace/submission hashes,
submitted files, check outputs, and watchdog evidence under each attempt ID.
Record unavailable private thinking as unavailable; do not claim access to it.
Keep large transcripts/workspaces outside git and retain them through sponsor
review; record their local paths in the evidence manifest.
Git contains manifests, compact check evidence, classifications and rationale,
setup/throughput summaries, and results pages, not workspaces or bulk artifacts.
Redact secrets.

Notification delivery is a gate: test the owner channel and record delivery
confirmation from the channel, not a reply by the owner. Send start, fault/stall,
round-complete and round-stopped notices with counts and report location. Journal
and retry failed deliveries; never claim an undelivered stop was notified.

## 6. Outcomes and sponsor adjudication

Every executed attempt ends in exactly one provisional class:

- Pass: the trusted checker accepts the submission.
- Model failure: a well-formed run produces an incorrect/missing submission or
  demonstrably loops while the inference/tools are healthy.
- Test fault: wrong/missing routing, broken tools/isolation, corrupt fixtures,
  invalid checker/oracle, lost evidence, host/provider outage, or runner failure.

The sponsor reads every non-pass with its transcript, submission, checker
output, and health evidence; Hermes does not decide disputed blame itself.
Passes retain evidence too. Ambiguity remains pending sponsor adjudication,
never an automatic model failure. Sponsor overrides are append-only records.
A faulted attempt is retained but excluded from scores and spread; repair and
redo the same cell/seed/setup. If repair changes task semantics or settings,
rerun all affected cells consistently after renewed approval. Do not count a
repair retry as another valid replicate. A round with unresolved required
cells has no final ranking. Per-model failure never aborts the queue.

## 7. Scores, spread, and reporting

For each family and replicate, score the number of rungs passed (0–16), each
worth one point independently: failing P3 but passing the rest scores 15, not
2. This measures attained ladder coverage, or effective height: on a monotone
pass pattern it equals the highest level reached; holes cost only their own
rung. Publish the full level-by-replicate matrix and clause failures so equal
coverage at different heights is visible, not called an identical frontier.
The family score is the median of three replicate totals; spread is maximum
minus minimum. Report all three totals and their range.

A score gap counts only when its absolute median difference is strictly larger
than BOTH models' spreads; otherwise the pair is tied on score. Rank per kind
by counted score gaps, ordering tied pairs by higher median scored-run decode
tokens/s; mark every speed-decided ordering. Speed never overrides a counted
gap. Publish pairwise comparisons and spreads; if pairwise rules form a cycle,
show the conflict rather than inventing a consistent total order. Equal speeds
remain tied. Report differing planning/coding rankings, not an overall rank.

One live results page per round reads only the runner's journal, never drives
the run, and refreshes automatically throughout execution. It shows:
- A visual map of every model × kind × rung × replicate, including controls,
  with states: not run, running, pass, model failure, test fault, pending sponsor
  review, excluded. Loading/grading remain running with the phase shown.
- Results so far: three scores, median and spread, per-kind rankings with
  speed-decided orderings marked, tokens/s and setup/revision per model, controls
  alongside outside local ranks, exclusions, latency, faults/retries and evidence.
  Incomplete scores/rankings are provisional and missing cells remain visible.
- Current model, task, replicate, elapsed time, last progress and the queue.
At round end, freeze and commit this same page as the per-round results page,
not a second report. Commit manifests and the sponsor's findings note reviewing
rankings, failures and limitations too, in later steps; no commit in this step.

## 8. Two-day envelope and one-change rounds

GPT-6.1-Sol (openai-codex), the non-subject builder, produces the complete
Hermes reference runs on unscored instances of every rung and all four tuning
cells after the initial gate and before subject tuning. These are usage samples,
not the deterministic grading oracle. Repeat affected reference runs
after the one allowed resize, before scored fixtures/ceilings are frozen.
Probe supported thinking modes on disjoint tuning instances with initial
generation ceilings derived from completed references using the fourfold rule
below; record hard limits and refer every ceiling hit to sponsor review.
For each tuning cell, B is four times the largest completed aggregate token
usage across builder references and subject probes/trials, including thinking
and subagents. Raise B when observations require it; censored samples cannot
establish adequacy. This supplies section 4's common tuning allocation.

Scoring ceilings likewise use four times the largest completed reference,
tuning, or pilot usage at that rung or a larger size across models/modes.
Publish samples and numeric ceilings before scoring; verify context/provider
headroom. Missing telemetry or tighter hard limits require sponsor review.
Ceilings never derive from speed or the schedule. A hit is pending review,
not automatic failure: preserve evidence, raise inadequate limits, and rerun
affected cells consistently. Report hits and censored usage, including zeros,
per model/family/phase; section 6 governs adjudication and incomplete rankings.

The compact ladders retain 1,056 attempts: 11 models × 2 families × 16 rungs ×
3 replicates. The following are planning assumptions, NOT measurements or
limits: mean aggregate output of 1,200 tokens per P attempt and 2,400 per C
attempt (including thinking/subagents), effective decode 25 tokens/s for every
route, 30 seconds per attempt for prefill/tools/checks/journaling/notifications,
one hour total model loading, and 25% retry reserve on attempt time. Compact
outputs and interaction difficulty, rather than bulk, motivate these targets.

| Scored-round projection | Central | High-usage sensitivity |
| --- | --- | --- |
| Mean generated tokens per attempt | 1,800 | 2,200 |
| Decode rate (tokens/s) | 25 | 25 |
| Other seconds per attempt | 30 | 35 |
| Generation hours | 21.12 | 25.81 |
| Other attempt hours | 8.80 | 10.27 |
| 25% retry reserve hours | 7.48 | 9.02 |
| Loading hours | 1.00 | 1.00 |
| Total scored-round hours | 38.40 | 46.10 |

Formula: 1,056 × (tokens / rate + other seconds) / 3,600 × 1.25 + 1.
This projects the scored round inside about two days, not preparation too.
Before admission, replace assumptions with per-model/rung pilot usage/rates
and measured overhead, publishing central and conservative projections. The
15-token/s eligibility floor does not establish schedule feasibility. Report
reference/probe, tuning, pilot, scoring, and combined costs separately; list
build and sponsor wait separately. If the measured scored round exceeds about
48 hours, use only the remaining resize allowance in section 2, or stop for
sponsor revision. Never omit subjects/trials/replicates or reduce headroom to
fit. An active overrun is notified and reported, not silently truncated.

Each round manifest states its hypothesis, single changed factor, baseline,
frozen task/check/setup hashes, eligible roster, seeds, budgets, expected
schedule, and required evidence before execution. Round 1 establishes a baseline
and tests whether these ladders yield stable per-family separation. Later rounds
change exactly one declared factor; hold everything else fixed. A confounding
infrastructure or semantic change invalidates affected comparisons and requires
an explicitly revised round, not an undocumented second intervention.

## 9. Next gate

Sponsor review of this revised design; no implementation, host/model calls,
tuning, scoring, or commits in this step.


