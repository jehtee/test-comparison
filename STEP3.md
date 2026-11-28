Step 3 report — November 28, 2026

Update: the sponsor-authorized local-only initial gate was attempted and rerun.
It remains blocked by a live decode-telemetry test fault; see INITIAL-GATE.md
and results/initial-gate-20261128.json for the current partial results. The
NOT RUN roster and no-model-calls statements below describe this earlier report,
not the subsequent attempts. Board delivery and LAN serving remain owner blockers.

Decision: BLOCKED, not complete. Local build/self-tests pass. The owner delivery,
home-network service and all-nine real initial-gate acceptance criteria have not
been established. No eligibility or ranking claims follow from these tests.

Repairs verified

The progressing actor shares its calibrated Watchdog and runs for three times
its running window; original calibration and assertions remain. Isolation
preflight tries ports 18080..18089, requires an unsandboxed TCP baseline and
fails closed on infrastructure failure. Actual macOS denial tests ran, not skips.

Gate fixtures now use the real identity and worker-result contracts, rather
than a fabricated PID-only identity or a separate samples file. Production gate
assessment reads status and meaningful_chunks as emitted by the actual worker.
Monitor test_fault and pending_review are no longer reported as out_protocol.

The coding public-test path now explicitly imports the isolated workspace and
resolves the interpreter executable without enlarging sandbox permissions.
A real sandboxed public-test import regression passes in both Python runtimes.

Work board event and log paths match the requested folder layout. All event
notes include the configured URL; only substantive counters append progress.
The CLI retains the board folder argument and blocks before any inferctl or
inference if its start notice is unconfirmed. Synthetic tests verify that block.

Real owner-channel integration remains incomplete: the inherited exact-event
receipt schema is only synthetic, not the owner's verified collector schema.
The CLI also does not wait for the real collector's minute-cadence acknowledgement.
No real receipt or Telegram delivery was claimed. No Telegram token was touched.

Actual verification

System Python: 81 tests, 30.450 seconds, OK.
Installed Hermes Python 3.14.9 with -I -S -B: 81 tests, 21.557 seconds, OK.
No tests were skipped. git diff --check passes.

Evidence directory (outside git):
/Users/sherlock/.hermes/artifacts/test-comparison/step3-20261128T103003Z

Final logs: final-system-python.log and final-installed-python.log.
Machine-readable summary: verification-final.json.
Earlier passing 80-test logs remain unchanged; the final suite adds the monitor
infrastructure-fault classification regression. HTTP verification is retained
in http-verification.json.

Results page

Verified locally: HTTP 200 from http://127.0.0.1:18080/, 80,067 bytes, with subject
and control labels present. The test server was stopped after verification.
Procfile serves read-only journal data under $DATA, bound to 127.0.0.1 at $PORT.

Hostname retrieved from this Mac: sherlock.
Requested home-network target: http://sherlock.local:18080/
That target is NOT verified, NOT currently served, and not a delivered LAN URL.

Live blockers

This session's higher-priority repository restriction forbids reading/writing
other folders under ~/workspaces, including the requested scaffolding board
and collector status. It also restricts test servers to 127.0.0.1. Consequently
there is no authorized real board schema inspection/delivery verification and
no LAN listener. These are execution constraints, not model failures.

Initial gate status for every subject: NOT RUN, blocked before inference.

TensorFold/Laguna-S-2.1-MLX-4bit
mlx-community/Devstral-Small-2-24B-Instruct-2512-4bit
mlx-community/KAT-Coder-V2.5-Dev-OptiQ-4bit
mlx-community/Mistral-Small-4-119B-2603-4bit
mlx-community/Qwen3.8-27B-4bit
mlx-community/Qwen3.8-Flash-Next-4bit
mlx-community/gemma-4-31b-it-4bit
mlx-community/gpt-oss-120b-MXFP4-Q8
inkling-2-mini

No inference host/model calls, reference runs, tuning or scored rounds occurred
in this continuation. No speed measurements, exclusions or rankings were invented.
Completing step 3 requires an environment authorized for the exact board/status
paths and home-network serving, then adapting/verifying real collector status
and running the nine initial gates with observed owner-channel progress.
