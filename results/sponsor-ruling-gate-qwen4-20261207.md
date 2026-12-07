# Sponsor ruling: Qwen4 entry gate (2026-12-07)

Job: entry gate for `qwen4:35b-a3b-nvfp4` (Ollama) only. Evidence: results/gate-qwen4-20261207.md.

Pass condition met:
- Three complete speed samples (75.1, 76.8, 73.7 tok/s), median 75.1, well above 15.
- Trivial real-path Hermes job passed its check.
- Verdict: in. No test faults. Commit 7447d59 touches only the gate report; no other subject's records changed.

No failures to rule on. No new lesson.

Next (owner decision, step 2): tune Qwen4 on the tuning tasks per DESIGN.md §4, Qwen4 only; sponsor reviews before its setup is frozen.
