# Flash shim route — 2026-12-16

Owner decision, second model, step 1 only. Pass: one real Hermes job through the existing comparison.qwen4_shim, selected with --model qwen3.8-flash-next:125b-mlx.

Native API acceptance was checked first with one-token diagnostic requests: false, true, "low", "medium", "high", "xhigh", "max". Rejected: none. Acceptance is not engagement evidence; engagement below is measured only on the real Hermes job.

## Real Hermes evidence

Artifacts: /Users/sherlock/.hermes/artifacts/test-comparison/flash-shim-20261216/retry-cold

Reused /Users/sherlock/.hermes/artifacts/test-comparison/inkling-shim-20261215/run.py and verify.py in place, parameterized by --model and --root. Installed Hermes ran via bin/hermes-runtime comparison.runtime. No new shim was written. The shared route now sends flash to http://127.0.0.1:18084/v1 while preserving provider identity.

Shim: python3 -m comparison.qwen4_shim --model qwen3.8-flash-next:125b-mlx --think true --num-ctx 65536 --log /Users/sherlock/.hermes/artifacts/test-comparison/flash-shim-20261216/retry-cold/shim.jsonl

- Thinking characters on the real job: 247.
- Completed streaming requests: 3.
- Native tool calls / successful tool results: 2 / 2.
- bench_read and bench_write both ran successfully.
- Call IDs round-tripped exactly: call_17dc05ffbe3c4e1a9388a12d859d7fd1, call_52130b06a6f54ca1bd6b7a0f49f799c5.
- Exact check passed: collected plan.json equals {"token":"shim-roundtrip-verified"} (JSON object equality, no extra keys).
- think=true and num_ctx=65536 on every shim request.
- Cold load: keep_alive=0 unload completed before the real job; ps-unloaded.json confirms flash absent.
- /api/ps after: name qwen3.8-flash-next:125b-mlx, context_length 65536, digest 5fcb32f20cb4640cdb758c05a09598c58a8608cd6624e26aa804aacf7f6923f8 (ps-after.json). Before snapshot retained in ps-before.json.
- inferctl verify --model qwen3.8-flash-next:125b-mlx succeeded before and after; exact outputs retained in identity-before.txt and identity-after.txt.
- results/setups.json is byte-for-byte unchanged; SHA-256 1d5944abb9a23acf2d0da2cbc602bab752e7d4f4d5a0d961d415e6f281319ef4.

The shim owned its port (preflight rejects an existing listener) and was terminated and waited for at job exit; the driver verified no listener remained. All scripts, logs, evidence and workspaces are local; nothing was installed or stored on Adlerbot. Only model-serving API/controller requests went there. No retune, pilot, scored run or frozen-setup change.

Verification: four shim regression tests passed, including flash streaming/non-streaming routing and context pinning; git diff --check passed before launch. The retained verifier checks thinking, tools, call IDs, exact output, provider route, context and inferctl identity. summary.json and sha256.json retain machine-readable evidence.
