# Thinking probe: inkling-2-mini and Qwen3.8-Flash-Next — 2026-12-09

Owner-directed, non-scored follow-up to `sponsor-ruling-qwen4-shim-scored-20261209.md`.

## Scored-route verdicts

- `inkling-2-mini`: **not engaged** on the scored OpenAI route (`reasoning_effort=minimal`): 0 thinking chars / 8,192 completion tokens; native false: 0 / 8,192; native true: 23,836 / 8,192.
- `qwen3.8-flash-next:125b-mlx`: **not engaged** on the scored OpenAI route (`reasoning_effort=medium`): 0 thinking chars / 6,031 completion tokens; native false: 0 / 8,192; native true: 18,942 / 8,192.

“Not engaged” means no observable thinking output: neither OpenAI response contained a reasoning field or `<think>` marker. Completion-token totals alone do not demonstrate thinking. This does not establish anything about inaccessible internal computation. Both models demonstrably emit thinking on native `think=true`.

## Per-call evidence

Every call returned HTTP 200 and a complete response body with completion usage. `length` means the diagnostic cap ended generation, not a finished answer; these are engagement probes, not quality measurements.

| Model | Route / mode | Think/reasoning field sent in request | Thinking chars | Completion tokens | Finish |
|---|---|---|---:|---:|---|
| inkling-2-mini | OpenAI, frozen scored setup | yes: `reasoning_effort="minimal"` | 0 | 8192 | length |
| inkling-2-mini | Native, off | yes: `think=false` | 0 | 8192 | length |
| inkling-2-mini | Native, on | yes: `think=true` | 23836 | 8192 | length |
| qwen3.8-flash-next:125b-mlx | OpenAI, frozen scored setup | yes: `reasoning_effort="medium"` | 0 | 6031 | stop |
| qwen3.8-flash-next:125b-mlx | Native, off | yes: `think=false` | 0 | 8192 | length |
| qwen3.8-flash-next:125b-mlx | Native, on | yes: `think=true` | 18942 | 8192 | length |

No other think/reasoning request fields were sent. Only native-on responses exposed `message.thinking`; all other calls exposed no thinking/reasoning message field. Thinking lengths are Unicode characters; completion counts are native `eval_count` or OpenAI `usage.completion_tokens`, not estimated thinking-token counts.

## Method and scope

Reused, without copying or editing, the original Qwen4 artifact `probe.py` through import: its fixed laboratory-move prompt, messages, HTTP request function and evidence writer. All six requests used that identical prompt, fresh messages, seed 271828, non-streaming output and the same probe-only 8,192-completion-token cap. No scored material was used.

Each model's existing `results/setups.json` setup was read unchanged. Its canonical setup hash exactly matches its cells in `scored-20261202T1858/manifest.json`:

- inkling: `dded8e5d0cc7cdae82e8d802c8910da580447bd0e5cf618076066844a29a0bd9`
- flash: `cbe30072d7d65661637a08fae3b7af145bbfd082ea7e89c014ff3aaa65f1ccd4`

OpenAI wire bodies were built by the installed Hermes `ChatCompletionsTransport` using the existing setup override merge, then serialized by the actual OpenAI SDK into an abort-before-network request hook. The reused probe sent those exact captured bodies to `/v1/chat/completions`. Provider resolution confirmed `custom_provider:adlerbot`, `chat_completions`, `http://192.168.40.110:8080/v1` for both models; neither uses the Qwen4 shim. No API credentials were retained.

Inkling has no frozen sampling override, so none was added. Flash used its frozen temperature 1.0, top_p 0.95, presence_penalty 0.0, top_k 20, min_p 0.0 and repeat_penalty 1.0. Native calls used those same per-model sampling overrides translated to native options, with only the paired boolean thinking control substituted. No effort sweep or retune was performed.

As in the original probe, no server context or keep-alive override was sent. The setup's Hermes context limits remain 80,912 / 87,772; these are not claims about loaded server context. Native `/api/ps` reported an unchanged loaded context throughout each model's three calls: inkling 65,536; flash 262,144. Identity reads before and after each model confirmed the requested model on engine `ollama`.

Ran serially in the foreground, with no `runner.pid`. Only ordinary model-selection/serving requests went to the inference host; no files, software, shim, setup changes or scored cells were placed there. Devstral was not involved. The host was left serving flash after its probe.

## Artifacts and verification

Artifacts: `/Users/sherlock/.hermes/artifacts/test-comparison/thinking-probe-inkling-qwen38flash-20261209`.

The local `probe-frozen.py` imports `/Users/sherlock/.hermes/artifacts/test-comparison/qwen4-thinking-probe-20261207/probe.py`. Per-model directories retain setup snapshots, source/prompt hashes, exact request bodies, full responses, summaries, model identity, show and loaded-context evidence. `sha256.json` inventories the retained evidence. All artifacts are local, outside git.

Verified six completed HTTP 200 calls, three per model, each with integer thinking-character and positive completion-token counts; the frozen setup hashes match the scored round. Both native positive controls emitted thinking, both negative controls emitted none, and both frozen OpenAI requests emitted none. Pass condition met; no scores or setups changed.
