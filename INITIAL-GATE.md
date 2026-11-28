Initial gate report — November 28, 2026

Status: BLOCKED / PARTIAL. The requested all-nine gate is not complete.
No subject has an accepted three-completion decode median. No tuning, pilot,
reference or scored work was started. No rankings follow from these attempts.

Scope and delivery

The sponsor authorized local-only notices for this initial gate, not rounds.
Local receipts were appended/read back through LocalSink. They are not delivery
to the owner. Board integration and LAN serving remain owner blockers; neither
was worked around. Tuning, pilot and scored notifications remain fail-closed.

Real execution

Models were switched through inferctl with the specified token-file argument;
identity came from inferctl server. Inference used Hermes's adlerbot provider,
the real isolated workspace, read/write brokers, collector and grader.
No credential contents were read. No inferctl/host sandbox refusal occurred.

Two retained batches:
A: /Users/sherlock/.hermes/artifacts/test-comparison/initial-gate-20261128T104000Z
B: /Users/sherlock/.hermes/artifacts/test-comparison/initial-gate-20261128T110403Z

Batch A used source commit b7b3d26. Buffered tool arguments exposed a test fault:
first-to-last stream timing did not span all generated tokens. Its eligibility
and speed claims are superseded and must not be used. Batch A was stopped;
Mistral had confirmed identity and a running worker, but no completed result.

A repair was committed as aa4ae33 and batch B reran Laguna, Devstral and KAT.
The repair rejects complete-JSON first tool deltas as first-token boundaries,
and attempted engine-log timing instead. Live evidence invalidated its assumed
MLX generation-end marker: Prompt Cache entries are emitted at request setup,
not a trustworthy response-end boundary. The sequential parser rejected the
observed logs. Laguna and KAT consequently have no defensible long measurements.
The implementation's engine timing is NOT live-validated and must not be used
for admission until repaired. Passing synthetic parser tests did not prove that
engine contract. Batch B was stopped before its Mistral switch completed.

After two failed measurement approaches, execution stopped rather than trying
a third. No comparison.gates or comparison.runtime process remained at the
final process check. Remaining gates are blocked by this unresolved test fault,
not excluded for model behavior. Both batches and original reports are retained.

Results

Subject | Identity confirmed | Job result | Median decode tokens/s | Verdict | Evidence
TensorFold/Laguna-S-2.1-MLX-4bit | yes | 3/3 transformations accepted | N/A | test fault | B/01
mlx-community/Devstral-Small-2-24B-Instruct-2512-4bit | yes | 0/3; textual pseudo-tool response | N/A | out (protocol; sponsor review) | B/02
mlx-community/KAT-Coder-V2.5-Dev-OptiQ-4bit | yes | 3/3 transformations accepted | N/A | test fault | B/03
mlx-community/Mistral-Small-4-119B-2603-4bit | yes, before only | interrupted for test fault; no completed result | N/A | test fault | A/04; B/04
mlx-community/Qwen3.8-27B-4bit | no | not run; blocked by test fault | N/A | test fault | B
mlx-community/Qwen3.8-Flash-Next-4bit | no | not run; blocked by test fault | N/A | test fault | B
mlx-community/gemma-4-31b-it-4bit | no | not run; blocked by test fault | N/A | test fault | B
mlx-community/gpt-oss-120b-MXFP4-Q8 | no | not run; blocked by test fault | N/A | test fault | B
inkling-2-mini | no | not run; blocked by test fault | N/A | test fault | B

Devstral's repeated failure is independent of the timing fault: the transcript
contains an executed bench_read followed by ordinary assistant text beginning
bench_write[ARGS], finish_reason=stop, rather than an executed bench_write.
worker-result.json records completed execution and gate_stages=0. Its failure
and evidence were written to gate-result.json and the journal before advancing.
The one long textual response in B measured 24.118515784934193 tokens/s over
826 completion tokens; that is NOT the required median of three. The raw report
labels its single-sample median numerically; this report deliberately does not.
Exact default-path model-versus-parser attribution still needs sponsor review;
there was no model-specific configuration or parser repair in these attempts.

Verification and provenance

97 system-Python tests passed in 30.315 seconds; git diff --check passed before
the repair commit. Live reruns, not unit tests, established the remaining fault.
Machine-readable reviewed results and evidence hashes:
results/initial-gate-20261128.json
Only result records enter git. Workspaces, conversations and runtime logs stay
at the external evidence paths above. Nothing was pushed.

Required before resuming

Establish a defensible decode measurement contract, repair the collector and
rerun affected gates before accepting any subject or continuing the roster.
Do not treat pending_review as admission, incomplete gates as model failures,
or the old eligible labels as accepted results. Step 3 remains incomplete.
