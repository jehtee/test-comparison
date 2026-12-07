# Qwen4-only tuning discovery (2026-12-07)

Subject: `qwen4:35b-a3b-nvfp4`, Ollama 0.40.21. No other subjects are included.
Evidence: `/Users/sherlock/.hermes/artifacts/test-comparison/tuning-qwen4-20261207/`.

Controls
- Live `/api/show`, `/api/ps`, maker guidance, Ollama OpenAI translation source and Hermes runtime option discovery are retained there as `show.json`, `ps.json`, `guidance.md`, `openai.go`, `openai-doc.html` and `runtime-options.json`.
- Sources: https://huggingface.co/Qwen/Qwen4-35B-A3B/raw/main/README.md and https://ollama.com/library/qwen4:35b-a3b-nvfp4 .
- OpenAI `reasoning_effort`: `none` (off), `low`, `high`, `xhigh` each accepted by the live model in separate one-token control probes; exact requests/responses and usage are retained in `control-*.json`. These are discovery probes, not tuning trials. Acceptance is not proof of distinct internal reasoning budgets.
- Sampled settings: temperature=1 / top_p=.95 / presence_penalty=0 and temperature=.7 / top_p=.8 / presence_penalty=1.5, from maker thinking/non-thinking recommendations. These are recommendations, not prohibitions on cross-mode use. No greedy setup is legal in this search; in particular no thinking with greedy.
- Context: native maximum 1,048,576; actual loaded server context 65,536. The unchanged discovery method gives a conservative byte-based fit bound of 86,072, exceeding the loaded context, so only Hermes context pin 65,536 is offered. Actual token overflow is not established by that byte upper bound. No server resize is requested through OpenAI.
- Unsupported explicit controls on this OpenAI route: server `num_ctx`, numeric thinking budgets, `preserve_thinking`, `top_k`, `min_p`, `repeat_penalty`. The latter sampling controls stay at published engine defaults (20, 0, 1), not claimed as explicit request overrides. Runtime sessions/tool limits retain defaults; delegation/subagents are unavailable through the registered broker. Ollama medium/max efforts are omitted because the maker publishes low/high/xhigh/off.

Execution contract
- `manifest.json` contains only Qwen4; `candidates.json` records six deterministic value/pair-coverage selections from eight legal combinations. Each gets all four cells; four unseen holdouts belong only to the selected candidate.
- Selection remains unchanged: passed checks first, then median of three independent direct no-tools SSE speed samples; minimum 15 tok/s. No scored tasks or feedback are used.
- Trial ceiling is 100,000 aggregate completion tokens, including thinking. Current shared code aliases/forces a 300,000-token backstop. This discrepancy is not repaired in shared code: the retained run-local `../qwen4-runtime-100k.py` bootstrap sets both policy constants to 100,000 in every worker. Direct probes are accounted separately.
- `identity-discovery*.json/txt` confirm inferctl's Ollama/Qwen4 identity before and after discovery. The runner repeats the checks before/after tuning.
- Runner: `/Users/sherlock/.hermes/artifacts/test-comparison/run-tuning-qwen4-20261207.py`. All evidence stays under the authorized artifact root. Notifications/progress are local; no shared site or subject records are rewritten.
- Completion report target: `results/step4-status-qwen4-20261207.md`, committed separately by the runner, with candidate cells/rates, selection, holdouts, usage and unrepaired test-fault evidence. Sponsor review remains pending; this job does not write `results/setups.json` or freeze a setup.

Verification: 20 tuning unit/integration/metadata/subject-filter tests passed with `python3 -m unittest discover -s tests -p 'test_tuning*.py' -q`. System Python lacks pytest; unittest is the existing tests' native runner.
