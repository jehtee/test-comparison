# Controls smoke setup — 2026-12-07

Sponsor ruling: `results/sponsor-ruling-regrade-20261207.md`.

This adds an isolated, unranked controls round; it does not modify the local scored round, its grading evidence, or the frozen subject setups.

## Routes and setup

- `claude-sonnet-5-5`: owner's Claude subscription, native `claude -p`, with stdio MCP exposing the existing workspace broker. Harness differs: the installed Hermes Anthropic resolver has no subscription credentials, while the native CLI is signed in through `claude.ai`. Native built-in tools, extra MCP servers, hooks, auto-memory and project settings are disabled; no model tuning is supplied. `--bare` is deliberately not used because it disables native OAuth/keychain authentication.
- `gpt-6.1-terra`: owner's ChatGPT subscription through the same installed Hermes agent path used by subjects, provider `openai-codex`, device-code authentication and the Codex Responses subscription endpoint. API-key/provider fallback is rejected. No frozen/tuned subject setup is applied.
- Exact returned model IDs are checked and written to each trial's `identity.json`, along with route, subscription authentication and harness difference. Credential values are not recorded.

The four queued cells are P1:1 and C1:1 for each control. Seeds are the scored-round seeds, not the pilot seeds. Existing preparation, workspace isolation, hidden grading checks, event journal, process monitor and 300-second liveness watchdog are reused. Controls enforce the sponsor's explicit 100,000 generated-token ceiling. The current subject runner's constant is 300,000; it is left unchanged rather than silently changing subject behavior or results.

## Verification before launch

- `python3 -m unittest discover -s tests -q`: 171 tests passed, with `TMPDIR=$HOME/.hermes/cache/scratch` to avoid macOS `/var` symlinks rejected by the workspace boundary.
- Real broker-read preflights through the actual worker entry points completed on both subscriptions: Claude returned `claude-sonnet-5-5` with 53 aggregate output tokens; Hermes returned `gpt-6.1-terra` with 68. These are connectivity/tool-integration probes, not smoke classifications.
- Regression tests cover exact roster/routes, scored seeds, controls-only preparation, subscription fallback rejection, exact identity, real MCP stdio/broker reads, page separation, authentication checks, token/wall-time evidence, and missing-identity test faults.

## Detached smoke run

Run artifacts: `~/.hermes/artifacts/test-comparison/controls-smoke-20261207T044758/`.

Launch entry point: `python3 -m comparison.controls --root <run-artifacts>` under `nohup`, with PID written to `~/.hermes/artifacts/test-comparison/runner.pid`.

The run renders on the existing page under Controls, using the existing renderer/service. Each trial records `identity.json`, `samples.json`, `classification.json`, worker and stream evidence. Classification records aggregate output tokens, labeled usage sources and wall seconds. `summary.json` records all four classifications, outcome counts and whether acceptance was met. Missing real identity or token evidence remains a test fault; the harness does not manufacture evidence or convert infrastructure errors into model failures.

At launch the smoke outcomes are pending. The sponsor explicitly requested ending the turn immediately after detached launch without polling; completion and zero test faults therefore cannot be claimed in this setup record.
