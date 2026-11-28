Runner and initial-gate integration

Status

Step 3 is not accepted: local self-tests pass, but real owner-channel delivery,
LAN serving and the nine initial subject gates remain incomplete. The initial
gate was attempted with local-only notices, but decode telemetry remains blocked
after a repair and rerun. See INITIAL-GATE.md for current partial results and
STEP3.md for earlier evidence. No scored, reference or tuning runs were performed.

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
route and setup. The scored queue is all nine subjects and two separate controls,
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

Procfile serves comparison.results on 127.0.0.1 at $PORT, reading $DATA/journal.jsonl.
For local verification, use port 18080. The read-only page renders the journal,
all subjects and separate controls, P/C matrices and provisional results.
Incomplete scored coverage does not produce final rankings. Reading a missing
journal does not create one. No LAN-reachable service is established by this file.

Owner notification and gate command

python3 -m comparison.gates ARTIFACT_DIRECTORY --board-folder BOARD_FOLDER
  --results-url RESULTS_URL [--board-status STATUS_PATH]

The process arguments retain BOARD_FOLDER. Events append at BOARD_FOLDER/events.jsonl
and substantive progress at BOARD_FOLDER/log.txt. Events use the owner's required
schema, including integer ts, hermes agent, delegation chain, purpose and URL.
Default external status is BOARD_FOLDER.parent/.workboard/status.json.
No Telegram credential is read by the notifier.

IMPORTANT: the current receipt matcher is a strict synthetic-test protocol,
not a verified implementation of the owner's collector status schema. Unknown
status fails closed. A local append/readback is not owner delivery. Until the
real collector status schema can be inspected in an authorized environment,
this adapter cannot establish that the owner received a notice. In board mode,
the CLI blocks before inferctl or inference when its start notice is unconfirmed.
It does not currently wait for a minute-cadence real collector to acknowledge a
new start.

Sponsor-authorized exception for initial eligibility gates only:

python3 -m comparison.gates ARTIFACT_DIRECTORY --local-notices

This explicit option uses the existing LocalSink at
ARTIFACT_DIRECTORY/local-notices.jsonl. Receipts in journal.jsonl are marked
channel=local-only: durable local append/readback, not owner-channel delivery.
An unconfirmed local start still blocks before inferctl. --local-notices cannot
be combined with --board-folder, --results-url or --board-status. Without it,
both --board-folder and --results-url remain required and board delivery remains
fail-closed. This exception does not authorize tuning, pilot or scored rounds;
their notification requirements remain fail-closed.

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
