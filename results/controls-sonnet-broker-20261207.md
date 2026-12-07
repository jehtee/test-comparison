# Sonnet controls broker repair — 2026-12-07

Sponsor ruling: `results/sponsor-ruling-controls-smoke2-20261207.md`. Terra results are unchanged.

- Renamed the CLI MCP server from reserved `workspace` to `bench`. The shared `claude_command` builder supplies the same isolated CLI configuration to the real probe and workers; there are no prefixed allowedTools arguments to update.
- Init events with MCP errors or any missing family-specific broker tool now immediately cancel the CLI process tree, retain the init event, and return `test_fault` with the init reason. Regression coverage feeds reserved-name, absent-tool and partial-tool init events through the worker, plus valid init and two-cell acceptance tests.
- Full suite: `TMPDIR=$HOME/.hermes/cache/scratch python3 -m unittest discover -s tests -q` — 175 tests passed.
- Real `claude -p` probe through `claude_command`: `claude-sonnet-5-5`, server `bench` connected, no MCP errors; init tools `mcp__bench__bench_read`, `mcp__bench__bench_run`, `mcp__bench__bench_write`. Evidence: `/Users/sherlock/.hermes/cache/scratch/sonnet-broker-probe-20261207T051354/trial-0001/probe-stream.jsonl`.
- Prepared only Sonnet P1:1 and C1:1 at `/Users/sherlock/.hermes/artifacts/test-comparison/controls-sonnet-20261207T051420`. Launched with nohup, scratch TMPDIR and positional root; PID 51413 written to `/Users/sherlock/.hermes/artifacts/test-comparison/runner.pid`.
- Single startup check after a 30-second wait: already finished, empty runner log, no usage error, 34 journal events. No subsequent polling.
- P1:1: pass, 553 aggregate output tokens, 12.449 seconds; C1:1: pass, 1464 aggregate output tokens, 18.183 seconds. Summary: 2 pass, 0 model_failure, 0 test_fault. Both init events list all required broker tools with no MCP errors; identity is `claude-sonnet-5-5`, route `claude-subscription`.
- Existing Controls renderer shows route, exact identity, aggregate tokens and wall time; per-cell evidence and summary remain in the run directory. No subject or Terra artifacts were altered.
