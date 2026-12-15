# Inkling native-thinking shim — 2026-12-15

Owner decision step 1 for inkling only, per `sponsor-ruling-owner-retune-inkling-flash-20261215.md`. Pass: one real Hermes job emitted 240 thinking characters and executed both workspace tools, with their call IDs returned to the model.

## Route

Reused `comparison.qwen4_shim` and its existing module launcher, adding `--model` (default remains Qwen4). Native request validation, upstream model identity, OpenAI response identity and request logs use the selected model. The shared routing helper now sends inkling through the same local adapter; Qwen4's route and defaults are preserved, and flash and all other model routes remain unchanged.

Exact shim launch (local machine only):

    python3 -m comparison.qwen4_shim --model inkling-2-mini --think true --num-ctx 65536 --log /Users/sherlock/.hermes/artifacts/test-comparison/inkling-shim-20261215/shim.jsonl

The adapter binds 127.0.0.1:18084 and forwards to Adlerbot's `http://192.168.40.110:8080/api/chat`. Provider readback was `custom_provider:adlerbot`, `chat_completions`, base URL `http://127.0.0.1:18084/v1`.

## Real Hermes evidence

Artifacts: `/Users/sherlock/.hermes/artifacts/test-comparison/inkling-shim-20261215`.

`run.py` used `bin/hermes-runtime comparison.runtime`, installed Hermes AIAgent, streaming OpenAI transport and the existing shim. Same explicit JSON task as Qwen4: read instruction.txt with bench_read, then write plan.json with bench_write containing exactly `{"token":"shim-roundtrip-verified"}`. The collected artifact passed that exact check.

| Measure | Observed |
|---|---:|
| Completed streaming requests | 3 |
| Native think control | true |
| Thinking characters (Unicode, shim logs) | 240 |
| Native completion tokens (includes thinking) | 165 |
| Native tool calls / successful tool results | 2 / 2 |
| Explicit num_ctx on every request | 65536 |
| Loaded context_length, `/api/ps` after job | 65536 |

Both bench_read and bench_write ran without errors. Generated call IDs `call_5acb3c8876a042d7b0864b89c26f74bb` and `call_c2757ceef33140658fb0106b9a8eb715` appear in Hermes assistant calls and returned tool messages. Hermes completed without an iteration-limit hit; every shim request completed.

`ps-after.json` retains exact served name `inkling-2-mini:latest`, digest `4645c417ab0fc438c3fe68628bc9130a4f5e8c51ea615964c112d8e29356af64`, runner `mlx` behind Ollama, and context_length 65536. `inferctl verify --model inkling-2-mini` succeeded before and after. The requested model identifier remains `inkling-2-mini`.

Retained: launch/config, input, worker log/result, events, conversation, collected output, shim logs, before/after `/api/ps`, identity reads, summary and SHA-256 evidence inventory. Recheck:

    python3 /Users/sherlock/.hermes/artifacts/test-comparison/inkling-shim-20261215/verify.py

## Verification and scope

Full suite: 214 passed, 1577 subtests passed, 5 warnings. Regression tests cover both models in streaming/non-streaming HTTP, selected-model validation, boolean thinking, tools, context pinning and unchanged flash routing. `git diff --check` passed.

Preflight initially applied the status-output identity parser to `inferctl verify`'s bare model name; corrected before any Hermes request. The evidence verifier initially expected an untagged `/api/ps` name; corrected to the exact returned `inkling-2-mini:latest`, without rerunning the job. Both recorded in LESSONS.md.

No frozen setup, score, sampling selection or serving installation changed. This diagnostic used explicit 65536 context and think=true, with no sampling overrides, not a tuned/frozen candidate. No tuning, pilot or scored task ran. The local shim was stopped after the job; Adlerbot was left serving inkling. Flash routing and subsequent owner-decision steps remain pending.
