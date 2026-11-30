# Single authorized ladder resize — 2026-11-30

Authority: sponsor-ruling-pilot-schedule-20261130.md and
sponsor-ruling-pilot-stop-20261130.md. This consumes the ONE resize.
The scored round remains six models × two families × 16 levels × three runs,
576 serial cells. The repeated pilot uses one run, 192 cells, per the ruling.
No setup, route, grader, watchdog or generation ceiling is changed.

## Workload change

P retains the ordered 16 constraint levels; counts/slack are in PLANNING.md.
Jobs fall from 4–32 to 2–8; workers from 2–4 to 2; slots from 12–72 to 8–20.
Precedence, optional/exclusion counts and slack shrink with the job graph.
Each level still passes the original clause-witness/independent-oracle gate.

C retains the ordered 16 levels, public operation counts and all 36 cumulative
clauses. Instead of writing complete method bodies from empty stubs, subjects
complete semantic sites in supplied control flow/boilerplate. Each cumulative
clause has a missing site; clauses sharing a source line share a site, not a
grading exemption. Sites grow from 6 to 28. Reference body line counts grow from
183 to 251. Unintroduced private helpers are omitted. Subjects may edit any
supplied code. Fixtures, seeded workloads and mutation grading are unchanged.
Each CONTRACT.md includes only current cumulative rules; later optional
parameters appear only at their introduction. C1/C2 contain none of the nine
later-operation names specified by the sponsor (case-insensitive word test).

## Projection method and limitations

Inputs: the stopped pilot at
~/.hermes/artifacts/test-comparison/pilot-20261130T063615Z, its manifest,
trial-0000 through trial-0031 classifications and first/last events. These are
all Laguna's complete first-run rung measurements, including every failure and
100k-ceiling result, without treating model failures as faults. Later partial
replicates are not substituted for this complete panel. The sponsor-voided
in-flight cell is excluded. Seconds below span first through last worker event,
not model switching. Original counts come from the pre-resize planning ladder.

For rung i:

- Authored-work fraction q_i = new units / old units, shown below.
- P units = jobs minus half the optional jobs, the generator's assignment count.
- C units = distinct missing semantic lines / reference source lines. This is
  an engineering workload proxy, NOT a measured token reduction.
- Projected tokens T_i = ceil(max(floor, observed_tokens_i × q_i)).
- P floor = ceil(4215 × 2/4) = 2108 tokens: observed P1 scaled by its resize.
- C floor = 2000 tokens, an explicit planning allowance for agent/setup reasoning,
  well above the 938-token C1 line-ratio estimate. It is not a measured C1 result.
- Residual H_i = max(0, observed_seconds_i − observed_tokens_i / Laguna_gate_rate).
- Projected non-decode overhead O_i = max(30 seconds, H_i × q_i).
  The 30-second floor allows collection/grading/loading overhead per cell;
  tool/prefill work is assumed to scale with authored work. No parallelism assumed.
- Model m hours = 3 × sum_i(T_i / gate_rate_m + O_i) / 3600.
- Final projected hours = 1.20 × sum_m(model_hours), a 20% contingency.

These assumptions project completion/reasoning/tool work approximately linearly
with authored-work units; looping failures need not scale this way. The C floor,
30-second overhead floor and 20% contingency are allowances, not confidence
bounds. If all original non-decode overhead persists instead of scaling, the
40-hour budget is not supported. Fresh smoke/pilot measurements must test this
assumption; this paper estimate does not establish real-route passability,
upper-rung separation, or measured schedule compliance. If the resized pilot
fails, stop for sponsor review; no second resize or seed retry.

### Gate rates and serial scored-round projection

Rates are gate measurements, not the later setup-tuning rates:
results/initial-gate-20261128.json (`median_decode_tokens_per_second`) and, for
Flash, ~/.hermes/artifacts/test-comparison/flash-ollama-20261129T031236Z/gate-result.json
(`tokens_per_second`). Model names match results/setups.json exactly.

| Model | Gate tokens/s | Three-run hours before contingency |
| --- | ---: | ---: |
| TensorFold/Laguna-S-2.1-MLX-4bit | 45.36649989704226 | 4.235554 |
| mlx-community/KAT-Coder-V2.5-Dev-OptiQ-4bit | 66.61326229607053 | 3.316083 |
| mlx-community/Qwen3.8-27B-4bit | 21.104549778785827 | 7.549578 |
| mlx-community/gemma-4-31b-it-4bit | 17.997283771361342 | 8.619462 |
| inkling-2-mini | 55.367928476402625 | 3.714827 |
| qwen3.8-flash-next:125b-mlx | 36.501394519763814 | 4.935687 |

Sum projected tokens across 32 rungs: 156936.
Sum projected overhead across 32 rungs: 1623.372104 seconds.
Base serial scored round: 32.371191 hours.
With 20% contingency: **38.845430 hours ≤ 40 hours**.

### Per-rung measured inputs and resized projection

All trial IDs belong to the stopped-pilot directory above. Seconds are rounded
to milliseconds here; computations retain full precision. Projected overhead
includes the 30-second minimum. `model_failure` remains a model failure.

| Rung | Trial | Observed status | Observed tokens | Observed seconds | New/old units | Projected tokens | Projected overhead seconds |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| P1 | trial-0000 | pass | 4215 | 121.772 | 2/4 | 2108 | 30.000 |
| P2 | trial-0001 | pass | 4851 | 139.568 | 3/6 | 2426 | 30.000 |
| P3 | trial-0002 | pass | 6869 | 202.424 | 4/8 | 3435 | 30.000 |
| P4 | trial-0003 | pass | 8510 | 248.241 | 4/10 | 3404 | 30.000 |
| P5 | trial-0004 | pass | 14394 | 416.517 | 4/12 | 4798 | 33.078 |
| P6 | trial-0005 | pass | 12718 | 374.361 | 4/14 | 3634 | 30.000 |
| P7 | trial-0006 | pass | 33505 | 1037.228 | 5/15 | 11169 | 99.562 |
| P8 | trial-0007 | pass | 20958 | 651.318 | 4/16 | 5240 | 47.337 |
| P9 | trial-0008 | pass | 33165 | 1046.630 | 4/18 | 7370 | 70.130 |
| P10 | trial-0009 | model_failure | 45181 | 1393.200 | 4/20 | 9037 | 79.458 |
| P11 | trial-0010 | model_failure | 48114 | 1495.887 | 4/22 | 8748 | 79.150 |
| P12 | trial-0011 | pass | 36236 | 1220.491 | 6/22 | 9883 | 115.023 |
| P13 | trial-0012 | model_failure | 100000 | 3552.282 | 6/23 | 26087 | 351.655 |
| P14 | trial-0013 | model_failure | 10094 | 250.976 | 6/24 | 2524 | 30.000 |
| P15 | trial-0014 | model_failure | 12281 | 303.903 | 6/26 | 2835 | 30.000 |
| P16 | trial-0015 | model_failure | 10052 | 254.638 | 6/28 | 2154 | 30.000 |
| C1 | trial-0016 | model_failure | 28601 | 732.327 | 6/183 | 2000 | 30.000 |
| C2 | trial-0017 | model_failure | 31427 | 851.060 | 8/183 | 2000 | 30.000 |
| C3 | trial-0018 | model_failure | 36902 | 1046.201 | 10/201 | 2000 | 30.000 |
| C4 | trial-0019 | model_failure | 100000 | 3156.104 | 12/217 | 5530 | 52.636 |
| C5 | trial-0020 | model_failure | 46598 | 1264.814 | 14/219 | 2979 | 30.000 |
| C6 | trial-0021 | model_failure | 32308 | 859.600 | 16/229 | 2258 | 30.000 |
| C7 | trial-0022 | model_failure | 28793 | 745.282 | 18/229 | 2264 | 30.000 |
| C8 | trial-0023 | model_failure | 59871 | 1731.460 | 20/233 | 5140 | 35.343 |
| C9 | trial-0024 | model_failure | 31626 | 850.740 | 22/238 | 2924 | 30.000 |
| C10 | trial-0025 | model_failure | 30699 | 832.939 | 24/251 | 2936 | 30.000 |
| C11 | trial-0026 | model_failure | 29793 | 777.990 | 26/251 | 3087 | 30.000 |
| C12 | trial-0027 | model_failure | 45741 | 1236.390 | 26/251 | 4739 | 30.000 |
| C13 | trial-0028 | model_failure | 28772 | 745.713 | 26/251 | 2981 | 30.000 |
| C14 | trial-0029 | model_failure | 42920 | 1161.396 | 27/251 | 4617 | 30.000 |
| C15 | trial-0030 | model_failure | 28873 | 746.257 | 28/251 | 3221 | 30.000 |
| C16 | trial-0031 | model_failure | 30550 | 794.843 | 28/251 | 3408 | 30.000 |

## Criterion 4 and suite verification

Execution: `python3 -m unittest discover -s tests -q`: 126 tests, OK,
including the new low-contract forbidden-operation test and cumulative-site test.
`planning.validate` and `coding.validate` both pass all 16 levels from serialized
starting snapshots. P accepts 32 witnesses, rejects 365 bad submissions including
221 clause mutants, and cross-checks 301 cases against its independent oracle.
C passes all references, rejects all 336 clause mutants, and records no faults;
intentional fault-injection probes remain classified as test faults.

Full external validation reports:
~/.hermes/artifacts/test-comparison/resize1-validation-20261130-final/planning/validation.json
~/.hermes/artifacts/test-comparison/resize1-validation-20261130-final/coding/validation.json

## Detached real-route smoke

Only Laguna P1/C1 are selected, through the existing Adlerbot route, frozen setup,
runner/monitor/watchdog and end-to-end grading. Fresh smoke seeds are 1811001
(P1) and 1811101 (C1); the repeated pilot uses a separate 1910000 base. Artifacts:
~/.hermes/artifacts/test-comparison/resize1-smoke-20261130-final.
Launch uses nohup; PID is recorded in ~/.hermes/artifacts/test-comparison/runner.pid.
The runner is not polled after launch. Its final grades are pending and must be
reviewed before any repeat-pilot launch; launch is not a claim that either cell passed.
