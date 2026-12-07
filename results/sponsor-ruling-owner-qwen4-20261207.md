# Owner decision: add Qwen4 as a subject (2026-12-07)

The owner added `qwen4:35b-a3b-nvfp4` (Ollama 0.40.21 on Adlerbot) to the subjects and asked that it be run through the test.

The round changes one thing: it adds one subject. Every other model's graded results stand. Qwen4 runs on the current checks, with the keyword-fixture fix (4c56371) already in, so its scores compare directly with the regraded results.

Order, each step gated on the last:
1. Speed: under 15 tokens/s on Adlerbot means it's out (BRIEF).
2. Tuning on the tuning tasks, with its setup frozen and recorded (criterion 5).
3. Smoke on the real route: P1 and C1, end to end (criterion 4).
4. Scored: 3 runs of every planning and coding level, same seeds as scored-20261202T1858, results on the same page.

The round must show Qwen4's planning and coding scores with spread, its time per level, and no open test faults.
