# Qwen4 step 4 tuning status

Subject: `qwen4:35b-a3b-nvfp4` (Ollama 0.40.21).
Evidence: `/Users/sherlock/.hermes/artifacts/test-comparison/tuning-qwen4-20261207`.
Provisional selection only; NOT frozen; sponsor review pending.
Coverage: 28/28 trials; six candidates × four cells plus four holdouts.
Trial ceiling: 100,000 aggregate completion tokens including thinking; direct probes separate.
The unchanged shared runtime defaults to/forces 300,000; run-local bootstrap sets both policy constants to 100,000 in every worker.
No scored tasks, pilot, smoke, or other subjects run.

## Controls and exclusions
Sources: show.json, ps.json, guidance.md (https://huggingface.co/Qwen/Qwen4-35B-A3B/raw/main/README.md), library.html (https://ollama.com/library/qwen4:35b-a3b-nvfp4), openai.go and runtime-options.json.
Context: native 1,048,576; actual serving 65,536. Conservative public-byte fit bound 86,072 exceeds serving context, so context remains pinned at 65,536 (the smaller fit and native maximum are unavailable). This byte upper bound does not establish actual token overflow. No claim that the OpenAI request resizes the server.
Thinking: none (off), low, high, xhigh verified on the live OpenAI route; medium/max advertised by Ollama but omitted as not maker-published modes. Explicit numeric thinking budgets and preserve_thinking overrides are unsupported by this route/discovery.
Sampling: published sampled settings (temperature=1, top_p=.95, presence_penalty=0) and (.7,.8,1.5); recommended for thinking and off respectively, not hard mode restrictions. Both non-greedy combinations are legal across efforts. All greedy combinations excluded before coverage selection, so no thinking with greedy. Six setups maximize value/pair coverage from eight legal combinations, per unchanged candidate selection.
top_k=20, min_p=0, repeat_penalty=1 remain published engine defaults; unsupported as explicit OpenAI request controls. No sampling override is claimed for those fields.
Session/tool limits retain Hermes defaults; subagents unsupported by the registered broker. Concurrency one. Context fit arithmetic and model digest: context-discovery.json. Exact template/model metadata: show.json.

## Candidate results
| Candidate | planning-small | planning-large | coding-small | coding-large | Median tok/s | Tokens |
|---|---|---|---|---|---:|---:|
| 0 | model failure | model failure | pass | pass | 77.05311093577575 | 2755 |
| 1 | model failure | model failure | pass | pass | 75.72501217797489 | 2078 |
| 2 | model failure | model failure | pass | pass | 76.39782756009201 | 3030 |
| 3 | pass | model failure | pass | model failure | 67.64885647424106 | 2217 |
| 4 | pass | model failure | pass | pass | 73.23614093375926 | 2203 |
| 5 | model failure | model failure | pass | pass | 77.50663927102943 | 1861 |

Exact candidate setups:
- Setup 0: `{"context": {"context_length": 65536}, "sampling": {"request_overrides": {"presence_penalty": 0.0, "temperature": 1.0, "top_p": 0.95}}, "session": {}, "subagents": {}, "thinking": {"request_overrides": {"reasoning_effort": "none"}}}`.
- Setup 1: `{"context": {"context_length": 65536}, "sampling": {"request_overrides": {"presence_penalty": 1.5, "temperature": 0.7, "top_p": 0.8}}, "session": {}, "subagents": {}, "thinking": {"request_overrides": {"reasoning_effort": "low"}}}`.
- Setup 2: `{"context": {"context_length": 65536}, "sampling": {"request_overrides": {"presence_penalty": 0.0, "temperature": 1.0, "top_p": 0.95}}, "session": {}, "subagents": {}, "thinking": {"request_overrides": {"reasoning_effort": "high"}}}`.
- Setup 3: `{"context": {"context_length": 65536}, "sampling": {"request_overrides": {"presence_penalty": 0.0, "temperature": 1.0, "top_p": 0.95}}, "session": {}, "subagents": {}, "thinking": {"request_overrides": {"reasoning_effort": "xhigh"}}}`.
- Setup 4: `{"context": {"context_length": 65536}, "sampling": {"request_overrides": {"presence_penalty": 1.5, "temperature": 0.7, "top_p": 0.8}}, "session": {}, "subagents": {}, "thinking": {"request_overrides": {"reasoning_effort": "none"}}}`.
- Setup 5: `{"context": {"context_length": 65536}, "sampling": {"request_overrides": {"presence_penalty": 0.0, "temperature": 1.0, "top_p": 0.95}}, "session": {}, "subagents": {}, "thinking": {"request_overrides": {"reasoning_effort": "low"}}}`.

Selected candidate: 4; median tok/s: 73.23614093375926.
Selected setup: `{"context": {"context_length": 65536}, "sampling": {"request_overrides": {"presence_penalty": 1.5, "temperature": 0.7, "top_p": 0.8}}, "session": {}, "subagents": {}, "thinking": {"request_overrides": {"reasoning_effort": "none"}}}`.
Selection: checks then independent three-sample median decode speed (15 tok/s floor). Best observed, not global optimum.

## Holdouts
Verdict: inconclusive.
- planning-small: pass; tokens 557; evidence /Users/sherlock/.hermes/artifacts/test-comparison/tuning-qwen4-20261207/subject-0/holdout-4-planning-small.
- planning-large: model failure; tokens 427; evidence /Users/sherlock/.hermes/artifacts/test-comparison/tuning-qwen4-20261207/subject-0/holdout-4-planning-large.
- coding-small: pass; tokens 520; evidence /Users/sherlock/.hermes/artifacts/test-comparison/tuning-qwen4-20261207/subject-0/holdout-4-coding-small.
- coding-large: pass; tokens 619; evidence /Users/sherlock/.hermes/artifacts/test-comparison/tuning-qwen4-20261207/subject-0/holdout-4-coding-large.

## Usage and test faults
Trial completion tokens (known, including retries): 16267; attempts without complete aggregate usage: 0.
Direct speed-probe completion tokens: 13824; control-discovery completion tokens: 4.
Per-request provider usage and fallback provenance: each trial events.jsonl and usage.json; retries retain separate evidence.
Input/prompt tokens are retained per request in events.jsonl, not charged to the completion-token ceiling.
Infrastructure discrepancy (not fixed): comparison/runtime.py forces the current 300k shared backstop, unlike this job’s 100k allocation; explicit launch-time override retained in qwen4-runtime-100k.py.
Observed faults (not fixed):
- Unexpected tracked changes: ['comparison/page.py', 'tests/test_page.py']

Every trial classification and evidence: trials.json and subject-0/*/classification.json. Original faults/retries remain in the journal and retained trial directories.
inferctl before/after: identity-before.json/txt and identity-after.json/txt.
results/setups.json and all other tracked records unchanged: see isolation.json.
