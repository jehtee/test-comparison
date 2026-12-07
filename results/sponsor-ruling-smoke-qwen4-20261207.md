# Sponsor ruling: Qwen4 freeze and smoke (2026-12-07)

Pass condition **met**.

- **Freeze:** `results/setups.json` holds Qwen4's candidate 4 setup (65,536 context, no reasoning, temperature 0.7, top_p 0.8, presence_penalty 1.5). The other entries are byte-identical. Smoke used the shared 300k backstop.
- **Suite:** green before launch (191 passed, 1,577 subtests).
- **Smoke:** P1 pass, C1 pass on the real Adlerbot Ollama route, with evidence kept (`smoke-qwen4-20261207`, summary outcomes [pass, pass]). There were no failures to judge and 0 test faults, so the scored run may start (owner decision step 4).
- **Failure reasons:** the shared runner now names the failing check, and a failing fixture tests it. This closes the open report-reason lesson. Scoring will show whether it holds on real failures.
- **Startup check:** the delayed check found the process already gone. The smoke had finished, so this was not a fault.
