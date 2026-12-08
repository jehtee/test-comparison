# Qwen4 thinking probe — 2026-12-07

Owner decision step 1 only. No tuning, scored tasks, setup changes, model switches, restarts, or context overrides.

## Result

Thinking engages through Ollama native `POST /api/chat`: `think=true` and every advertised named level produce 19,066–24,618 characters in `message.thinking`, compared with zero for `think=false`. Native engagement is demonstrated, not just control acceptance.

It does **not visibly engage through the current Hermes OpenAI route**. All eight `reasoning_effort` values tested return no reasoning field or thinking content. A real request built by the installed Hermes transport and sent by its OpenAI SDK with native `think=true` in `extra_body` also returns zero thinking. Do not proceed to retuning as if Hermes thinking were enabled.

## Method and evidence

Artifacts: `/Users/sherlock/.hermes/artifacts/test-comparison/qwen4-thinking-probe-20261207`.

`prompt.txt` is one fixed, synthetic laboratory-move planning prompt, independent of tuning/scored material. Every request uses the identical user message, seed 271828, temperature 1, top_p 0.95, presence_penalty 0, non-streaming output and an 8,192-completion-token diagnostic cap. This cap is probe-only, not a changed test backstop. Requests run serially with fresh messages, without changing loaded context or keep-alive. This is a control-engagement probe, not a quality or speed comparison; cache effects and stochastic outputs are not controlled replicates.

`show.json` advertises thinking values `false, low, medium, high, xhigh, max`, default `high`; native boolean `true` is also accepted. OpenAI efforts include the translation's advertised aliases `minimal` and `ultra`. Every table request returned HTTP 200.

Completion counts are native `eval_count` or OpenAI `usage.completion_tokens`, including thinking where emitted. Thinking length counts Unicode characters in `message.thinking` (native), or `message.reasoning`/`reasoning_content` (OpenAI). Separate thinking-token counts are not reported by this server; none are estimated. Wall times cover the full HTTP request and body receipt, not just decode. `length` means the probe cap was reached: these rows establish engagement only, not completed reasoning or answer quality. Enabled native rows have no final answer before the cap.

| Route | Control | Completion tokens | Thinking chars | Wall seconds | Finish |
|---|---|---:|---:|---:|---|
| Native `/api/chat` | `think=false` | 6649 | 0 | 79.442 | stop |
| Native `/api/chat` | `think=true` | 8192 | 19066 | 98.045 | length |
| Native `/api/chat` | `think=low` | 8192 | 23937 | 101.384 | length |
| Native `/api/chat` | `think=medium` | 8192 | 24441 | 100.502 | length |
| Native `/api/chat` | `think=high` | 8192 | 24100 | 100.410 | length |
| Native `/api/chat` | `think=xhigh` | 8192 | 24618 | 101.995 | length |
| Native `/api/chat` | `think=max` | 8192 | 22869 | 99.492 | length |
| OpenAI `/v1/chat/completions` | `reasoning_effort=none` | 8192 | 0 | 95.136 | length |
| OpenAI `/v1/chat/completions` | `reasoning_effort=minimal` | 8192 | 0 | 95.426 | length |
| OpenAI `/v1/chat/completions` | `reasoning_effort=low` | 8192 | 0 | 95.291 | length |
| OpenAI `/v1/chat/completions` | `reasoning_effort=medium` | 8192 | 0 | 95.035 | length |
| OpenAI `/v1/chat/completions` | `reasoning_effort=high` | 8192 | 0 | 94.591 | length |
| OpenAI `/v1/chat/completions` | `reasoning_effort=xhigh` | 8192 | 0 | 95.822 | length |
| OpenAI `/v1/chat/completions` | `reasoning_effort=ultra` | 8192 | 0 | 95.003 | length |
| OpenAI `/v1/chat/completions` | `reasoning_effort=max` | 3263 | 0 | 37.711 | stop |
| Hermes transport → OpenAI | `extra_body={"think":true}` | 8192 | 0 | 94.807 | length |

OpenAI responses expose ordinary final-answer content, without `<think>` tags or separate reasoning. Zero here means no observable thinking output, not proof about inaccessible internal computation.

## Actually loaded context and engine

inferctl reports active engine `ollama`, model `qwen4:35b-a3b-nvfp4`, before and after the main matrix. Endpoint is `http://192.168.40.110:8080`; Ollama version is 0.40.21. `/api/ps` before, after every matrix request, and after the Hermes live check consistently reports `context_length=65536`. The model digest is `3586b16b4539c00b95fe3314a68008c45077540e0b490edea14495a1c22dcfb0`. `/api/ps` labels the underlying runner `mlx`; that is the runner behind the active Ollama engine, not an inferctl engine switch. Raw identity, version, show and ps responses are retained.

## Can Hermes send the engaging control?

The actual resolved Adlerbot provider is `custom_provider:adlerbot`, API mode `chat_completions`, base URL `http://192.168.40.110:8080/v1` (`hermes-wire.json`).

Hermes accepts `AIAgent(..., request_overrides={"reasoning_effort":"high"})`; alternatively `request_overrides={"extra_body":{"reasoning_effort":"high"}}`. Installed `agent/transports/chat_completions.py:574–579,615–619` applies these overrides, and the OpenAI SDK serializes either form as top-level `reasoning_effort` on `/v1/chat/completions`. `hermes-wire-check.py` verifies both using the real transport and SDK with a request hook that aborts before network; it invents no response. `hermes-wire.json` records only URL/body, never credentials. The matrix tests those actual wire controls against the server: neither engages visible thinking.

Hermes can likewise serialize `request_overrides={"extra_body":{"think":true}}`, but this stays an OpenAI chat-completions request, not a native Ollama request. `hermes-live-check.py` actually sends that request through the installed Hermes transport and SDK to Adlerbot; its captured request and real response are `15-hermes-openai-think-true-{request,response}.json`. It does not engage thinking either.

Therefore there is no demonstrated working thinking control for Hermes on the current route. The demonstrated working wire form is a native `/api/chat` body containing `"think":true` or a named level, with output in `message.thinking`. Hermes would need a native Ollama transport/adapter (including native message, options, streaming and thinking parsing), or a corrected OpenAI-route translation that preserves the thinking control. Merely changing an effort value, adding `extra_body.think`, or pointing an OpenAI client at `/api/chat` is not a verified solution. No transport or serving changes were made in this job.

Current authoritative Hermes references were retrieved from https://hermes-agent.nousresearch.com/docs/user-guide/configuration and https://hermes-agent.nousresearch.com/docs/user-guide/configuring-models (HTML snapshots in artifacts); the installed transport and actual wire behavior, not generic effort documentation, decide this result.

Reproduce the matrix with artifact `probe.py`; Hermes serialization/live checks have their own scripts. Exact requests, full responses, per-request timings, prompt, summary, transport-source snapshot and SHA-256 evidence manifest remain under the artifacts root, outside git.
