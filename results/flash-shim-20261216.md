# Flash shim route — 2026-12-16

Status: prepared for detached execution; no route pass claimed yet.

Owner decision, second model, step 1 only: qwen3.8-flash-next:125b-mlx through the existing comparison.qwen4_shim, --think true, --num-ctx 65536. No retune.

The existing inkling route proof and verifier were parameterized in place with --model and --root. The proof first checks native acceptance of false, true, low, medium, high, xhigh and max; acceptance is not thinking-engagement evidence. It then runs one real Hermes job via bin/hermes-runtime comparison.runtime. It rejects an occupied shim port and terminates/waits for its own shim at exit.

Artifacts: /Users/sherlock/.hermes/artifacts/test-comparison/flash-shim-20261216
Driver: finish.py in that directory. Reused proof: ../inkling-shim-20261215/run.py and verify.py.
PID file: /Users/sherlock/.hermes/artifacts/test-comparison/runner.pid

The driver will record accepted values, real-job thinking characters, successful bench_read/bench_write calls, exact call-ID round trips, exact JSON check, /api/ps context, inferctl before/after and unchanged setups. It will replace this pending report and commit the verified result without pushing. Failures remain in failure.txt and finished.json; they are not reported as passes.

Prelaunch verification: 4 shim regression tests passed, including flash streaming/non-streaming and unchanged unrelated routing. git diff --check passed. No frozen setup was edited. All test artifacts and code remain local; only serving/controller API requests go to Adlerbot.
