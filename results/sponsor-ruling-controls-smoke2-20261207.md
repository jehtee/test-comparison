# Sponsor ruling: controls smoke (controls-smoke-20261207T045916)

Pass condition: 4 cells, each a pass or a model failure, 0 test faults, with evidence. **Not met.**

| Cell | Recorded | Ruling |
|---|---|---|
| Terra P1:1 | pass, 446 tok | pass |
| Terra C1:1 | pass, 505 tok, 32 s | pass |
| Sonnet P1:1 | model_failure, 613 tok, 18 s | **test fault** |
| Sonnet C1:1 | model_failure, 325 tok, 11 s | **test fault** |

Evidence (trial-0000/events.jsonl init event): `mcp_servers: []`, `mcp_server_errors: [{name: "workspace", type: "reserved_name"}]`. The Claude CLI refused the broker's server name, so Sonnet ran with no tools at all. The prompt cache was about 690 tokens, which leaves no room for tool definitions. Sonnet then wrote its `read`/`bash` calls as text. That is the harness's doing, not the model's. The earlier text-tool-call rulings (Devstral, gpt-oss) don't apply: there the tools were offered.

Fix (new failure kind, recorded in LESSONS.md):
- Rename the MCP server in `comparison/controls.py`.
- If the init event has `mcp_server_errors`, or doesn't list the broker's tools, classify the cell as a test fault and stop the cell.

Then rerun the two Sonnet cells. The Terra cells stand.
