Runner and initial-gate integration

Status

Initial gate complete: six admitted subjects, Devstral and Mistral-Small-4 out
for model failure. See INITIAL-GATE.md and results/gate-verdicts.json. Step 4
runs disjoint tuning only, stopping before pilot for sponsor review. There are
no Sol reference runs; Sonnet and Terra remain untuned default controls.

Interfaces

comparison.runner.Journal(path).append(kind, **data) and .read() provide a
serialized, fsynced, hash-chained JSONL journal. Unterminated tails are retained
before recovery; corrupt complete records fail closed. Runner uses queued,
loading, ready, running, grading, provisional and final transitions, append-only
outcomes/adjudications, route pauses and interrupted-attempt recovery.

Events include model metadata, attempt/transition/outcome/adjudication, actor,
progress, watchdog_calibration, route_pause/route_resume, notice and delivery.
A model event identifies model and gate, and may carry tokens_per_second,
exclusion and evidence. Attempt events identify model, replicate, family, level,
route and setup. The scored queue is the six admitted subjects and two controls,
three replicates, P then C, levels 1 through 16. Gates do not run that queue.

Watchdog records calibrated phase baselines/windows. Only meaningful counters
advance inactivity; repeated unchanged tool failures and generation ceilings
are recorded separately. Generation ceilings and uncertain blame need review.
monitor_process launches authorized argv in a new process session, records
progress, and cancels the process group and enumerated descendants.

comparison.isolation.Workspace(root, start, editable) creates fresh snapshots
outside the repository. read/write/collect/hashes reject symlinks, traversal,
changed protected inputs and executable planning outputs. Planning is JSON-only.
Only submitted coding/public-test subprocesses use sandbox_command; trusted
Hermes does not. The macOS sandbox denies network and external data access.
Readonly interpreter/stdlib material must be explicit. Isolation preflight proves
an unsandboxed TCP baseline on an available port in 18080..18089 before proving
the sandbox denial; failed baselines or exhausted ports are test faults.

bin/hermes-runtime discovers the installed Hermes runtime and bootstraps the
worker; it does not invoke the default subject as a builder. Coding public tests
run in the workspace under isolated Python, with the workspace explicitly on
sys.path and the resolved executable inside the allowed interpreter prefix.

Results page

comparison/page.py is the sole renderer. python3 -m comparison.page writes
~/.hermes/artifacts/test-comparison/site/index.html; existing infrastructure
serves it at http://192.168.50.100:18080/. Rendering is one-shot only, on run
start/end and after each graded cell; there is no background renderer or browser
auto-refresh. Reload by hand to see changes. Do not start a LAN server or edit
scaffolding. comparison/results.py retains scoring, ranking and read-only
journal access, without rendering or serving.

The tuning controller writes site-state.json after every state change and
invokes that renderer. steps.tuning.status is running during tuning. Every
admitted model has a tuning record: done, total=28, running, setup, note.
The 28 runs are 24 search trials and four holdouts; speed probes do not count.
ops-status.json describes current work and the next stage. Controls use default
setups only in scoring, disclosed on the page, unranked and nongating.

Owner notification and gate command

python3 -m comparison.gates ARTIFACT_DIRECTORY --board-folder BOARD_FOLDER
  --results-url RESULTS_URL [--board-status STATUS_PATH]

The process arguments retain BOARD_FOLDER. Events append at BOARD_FOLDER/events.jsonl
and substantive progress at BOARD_FOLDER/log.txt. Events use the owner's required
schema, including integer ts, hermes agent, delegation chain, purpose and URL.
Default external status is BOARD_FOLDER.parent/.workboard/status.json.
No Telegram credential is read by the notifier.

For tuning use ArtifactBoardChannel: append the same board events/progress
schema to ~/.hermes/artifacts/test-comparison/board/events.jsonl and log.txt.
An external relay forwards these to the owner. Notes include the page URL.
Durable local acknowledgment means spool acceptance, not owner delivery; no
additional receipt protocol is required. Failed local writes stop inference.

Step 4 command: python3 -m comparison.tuning --artifacts ARTIFACT_DIRECTORY.
The runner discovers supported settings and bootstrap limits, measures watchdog
baselines from retained gate telemetry, runs six four-cell setups plus four
holdouts per admitted subject, and freezes only after passing holdouts. Usage
allowances use that subject's own completed samples times four; ceiling hits
stop for sponsor review. Launch with nohup; store its PID in the artifact root's
runner.pid. The external supervisor waits for exit; do not poll the runner.

Initial gates switch and identify subjects through inferctl and use provider
adlerbot through the real Hermes SDK for the trivial job. Job instrumentation
retains requests/chunks/usage but never computes admission speed. Separately,
comparison.probes requests exactly three direct-host no-tools plain streamed
completions while the same process is loaded. Each asks for at least 512 tokens,
with a 768-token cap. Raw request JSON, SSE, per-line monotonic timestamps and
usage are retained under probe-1..3. Rate is (server completion_tokens - 1) /
(last token time - first token time). Exactly three defensible rates are required
for the median; missing measurements are explicit open test faults. Engine logs
are diagnostic evidence only, never a timing fallback. inferctl confirms identity
before the job and after the probes. Subject faults do not halt the roster.
Test faults and monitor pending-review results are not subject exclusions.
Results and workspaces are not interchangeable: only reviewed results enter git;
workspaces, runtime logs and other generated artifacts remain outside the repo.
