Initial gate report — November 28, 2026

Status: ALL-NINE ATTEMPTS COMPLETE; admission remains blocked by open test faults.
Four subjects are in, none out, five test faults still open. All nine real jobs
and 27 separate speed requests were attempted. There are 24 valid samples and
eight defensible medians; Flash-Next has no rate. No tuning or scoring occurred.

Measurement and evidence

The in-job speed route and engine-log fallback were deleted, not repaired a
third time. Commit 35e2015 implements three separate direct-host plain streamed
OpenAI-compatible completions per subject: no tools, at least 512 output tokens
requested, max_tokens=768, streamed server usage. All 24 valid responses report
768 completion tokens. The rate is (server completion_tokens - 1) divided by
the first-to-last meaningful content/reasoning receive interval, excluding
loading/prefill. Usage-only and finish-only chunks do not define endpoints.
The gate uses the median of exactly three valid samples and the 15 tokens/s floor.

E: /Users/sherlock/.hermes/artifacts/test-comparison/initial-gate-20261128T112302Z-direct

Each E/NN retains requests, raw SSE, monotonic byte/line timing, usage, job
events, worker results and collected workspace evidence. final-evidence-audit.py
replayed all 27 retained streams, recomputed the 24 rates/eight medians, and
checked every collected plan against its fixture. Missing Flash samples stay
null. evidence-sha256.json pins 244 evidence files; the git result pins its hash.

Earlier invalid batches remain evidence only, not measurements or exclusions:
A: /Users/sherlock/.hermes/artifacts/test-comparison/initial-gate-20261128T104000Z
B: /Users/sherlock/.hermes/artifacts/test-comparison/initial-gate-20261128T110403Z

Results

Rates below are rounded to three decimals; machine-readable results retain full
precision. Job counts are transformations accepted, not worker exit status.

Subject | Job | Three rates (tokens/s) | Median | Verdict | Evidence
TensorFold/Laguna-S-2.1-MLX-4bit | 3/3 | 45.366, 45.383, 45.334 | 45.366 | in | E/01
mlx-community/Devstral-Small-2-24B-Instruct-2512-4bit | 0/3 | 23.867, 22.709, 23.182 | 23.182 | test fault still open | E/02
mlx-community/KAT-Coder-V2.5-Dev-OptiQ-4bit | 3/3 | 65.743, 66.840, 66.613 | 66.613 | in | E/03
mlx-community/Mistral-Small-4-119B-2603-4bit | 0/3 | 58.814, 58.631, 58.665 | 58.665 | test fault still open | E/04
mlx-community/Qwen3.8-27B-4bit | 3/3 | 20.659, 21.105, 21.221 | 21.105 | in | E/05
mlx-community/Qwen3.8-Flash-Next-4bit | 0/3 | N/A, N/A, N/A | N/A | test fault still open | E/06
mlx-community/gemma-4-31b-it-4bit | 3/3 | 18.075, 17.997, 17.905 | 17.997 | in | E/07
mlx-community/gpt-oss-120b-MXFP4-Q8 | 0/3 | 59.365, 59.049, 59.020 | 59.049 | test fault still open | E/08
inkling-2-mini | 3/3 | 55.368, 52.706, 59.914 | 55.368 | test fault still open | E/09

Attribution and remaining faults

Devstral: E/02/events.jsonl and conversation.json show an executed bench_read,
then a second assistant response containing textual bench_write[ARGS], no
structured write, finish_reason=stop, and zero accepted stages. inferctl's
supported operational logs do not expose pre-parser generated tokens; neither
the current nor retained historical evidence establishes whether [TOOL_CALLS]
was generated before that text. Its absence after parsing is not proof of model
omission. Attribution is a TEST FAULT STILL OPEN, not model failure; no guessed
parser/request repair was made. See E/attribution-review.json and E/02 engine logs.

Mistral-Small-4: ten structured calls, five incorrect writes independently
rejected by the exact comparator, zero accepted stages. No current textual
marker leak; historical marker attribution remains open under the same raw-token
standard. See E/04/events.jsonl, worker-result.json and retained engine logs.

Flash-Next: E/06/loading-log.txt records "Model type qwen4_exp not supported."
The switch failed; a permitted direct-module alternative attempted the real job
and all three probes, all failing HTTP404 generation. Stable reported model/PID
is not successful serving. See E/06/blocked-route-attempt.json and probe evidence.

GPT-OSS: Harmony tool/channel syntax arrived as assistant content; no tool ran.
Raw pre-parser attribution is unavailable. The controller's out_protocol is
retained as raw_gate, not adopted as a model exclusion. See E/08/events.jsonl
and conversation.json.

inkling-2-mini: exact model/engine reported before/after, but inferctl supplies
no numeric Ollama PID. The bounded direct alternative completed 3/3 stages and
all three probes; it did not supply the full controller watchdog or clear
identity admission. See E/09/blocked-route-attempt.json and alternative-*.txt.

Identity and verification

inferctl identity was retained before/after every subject, including both
blocked-route alternatives. The eight MLX identities reported stable exact
model/engine/numeric PID; Flash's loader still failed. Ollama PID admission was
not waived. The original full-identity replay failed and remains preserved;
the separate successful final audit explicitly leaves admission_complete=false.

96 system-Python tests passed again after these reports in 31.241 seconds;
E/final-automated-tests.txt retains the output. The git record also pins the
earlier 96-test, 31.116-second run. git diff --check passed.
Machine-readable reviewed results: results/initial-gate-20261128.json.
Only result records enter git; artifacts remain external. Nothing was pushed.
Local-only notices apply to this initial gate only and do not prove owner
delivery. Later tuning, pilot and scored notices remain fail-closed. No host
installation/storage, global Hermes configuration or other profile was changed.
