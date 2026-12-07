# Controls smoke setup — 2026-12-07

Sponsor ruling: `results/sponsor-ruling-regrade-20261207.md`.

This adds an isolated, unranked controls round; it does not modify the local scored round, its grading evidence, or the frozen subject setups.

## Routes and setup

- `claude-sonnet-5-5`: owner's Claude subscription, native `claude -p`, with stdio MCP exposing the existing workspace broker. Harness differs: the installed Hermes Anthropic resolver has no subscription credentials, while the native CLI is signed in through `claude.ai`. Native built-in tools, extra MCP servers, hooks, auto-memory and project settings are disabled; no model tuning is supplied. `--bare` is deliberately not used because it disables native OAuth/keychain authentication.
- `gpt-6.1-terra`: owner's ChatGPT subscription through the same installed Hermes agent path used by subjects, provider `openai-codex`, device-code authentication and the Codex Responses subscription endpoint. API-key/provider fallback is rejected. No frozen/tuned subject setup is applied.
- Exact returned model IDs are checked and written to each trial's `identity.json`, along with route, subscription authentication and harness difference. Credential values are not recorded.

The four queued cells are P1:1 and C1:1 for each control. Seeds are the scored-round seeds, not the pilot seeds. Existing preparation, workspace isolation, hidden grading checks, event journal, process monitor and 300-second liveness watchdog are reused. Controls import the runner's shared 300,000 completion-token runaway backstop, exactly as the subjects do, per `results/sponsor-ruling-controls-smoke-20261207.md`.

## Verification before launch

- `python3 -m unittest discover -s tests -q`: 172 tests passed on relaunch, with `TMPDIR=$HOME/.hermes/cache/scratch` to avoid macOS `/var` symlinks rejected by the workspace boundary. A positional-root entry-point regression now complements the shared-backstop assertion.
- Real broker-read preflights through the actual worker entry points completed on both subscriptions: Claude returned `claude-sonnet-5-5` with 53 aggregate output tokens; Hermes returned `gpt-6.1-terra` with 68. These are connectivity/tool-integration probes, not smoke classifications.
- Regression tests cover exact roster/routes, scored seeds, controls-only preparation, subscription fallback rejection, exact identity, real MCP stdio/broker reads, page separation, authentication checks, token/wall-time evidence, and missing-identity test faults.

## Detached smoke run

Run artifacts: `~/.hermes/artifacts/test-comparison/controls-smoke-20261207T045916/` (fresh relaunch; the prior `controls-smoke-20261207T044758` ran no cells).

Launch from the repository: `TMPDIR=$HOME/.hermes/cache/scratch nohup python3 -m comparison.controls <run-dir> > <run-dir>/runner.log 2>&1 < /dev/null &`, using the positional root. Write `$!` to `~/.hermes/artifacts/test-comparison/runner.pid`.

The run renders on the existing page under Controls, using the existing renderer/service. Each trial records `identity.json`, `samples.json`, `classification.json`, worker and stream evidence. Classification records aggregate output tokens, labeled usage sources and wall seconds. `summary.json` records all four classifications, outcome counts and whether acceptance was met. Missing real identity or token evidence remains a test fault; the harness does not manufacture evidence or convert infrastructure errors into model failures.

The single startup check, after a 30-second wait, confirmed PID 48159 alive, no usage error in `runner.log`, 27 journal events (past the queue event, with cells started), and the Controls smoke section rendered on the page. No further polling was performed. Completion acceptance remains pending: four cells, each pass or model_failure, zero test faults, with route, model identity, tokens and wall time retained in each cell's evidence and shown under Controls.
