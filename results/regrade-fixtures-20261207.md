Offline fixture regrade (no model calls).
Verification: 178 tests pass with TMPDIR=/Users/sherlock/.hermes/cache/scratch; the new exact-signature/broken-reference regression covers all 16 levels.
Outcome: 384/384 coding cells regraded; passes 240 -> 295; 10 test_fault_rerun cells; no models launched.
Optional API arguments are keywords; portable event args retain their contract format.
C4–C5 invalid expected boundary uses an equivalent invalid-resource event; oracle bytes unchanged.
Every coding cell graded: 384; retained submissions ordered by filesystem mtime, deduplicated by SHA-256.
Old passes and all planning classifications stand; old/new classifications are retained in JSON and on disk.

run | model | band | cells | old pass | new pass | rerun
controls-full-20261207T1328 | claude-sonnet-5-5 | C1–3 | 9 | 9 | 9 | 0
controls-full-20261207T1328 | claude-sonnet-5-5 | C4–10 | 21 | 5 | 21 | 0
controls-full-20261207T1328 | claude-sonnet-5-5 | C11–16 | 18 | 14 | 14 | 0
controls-full-20261207T1328 | claude-sonnet-5-5 | P1–3 | 9 | 9 | 9 | 0
controls-full-20261207T1328 | claude-sonnet-5-5 | P4–10 | 21 | 21 | 21 | 0
controls-full-20261207T1328 | claude-sonnet-5-5 | P11–16 | 18 | 18 | 18 | 0
controls-full-20261207T1328 | gpt-6.1-terra | C1–3 | 9 | 9 | 9 | 0
controls-full-20261207T1328 | gpt-6.1-terra | C4–10 | 21 | 1 | 21 | 0
controls-full-20261207T1328 | gpt-6.1-terra | C11–16 | 18 | 18 | 18 | 0
controls-full-20261207T1328 | gpt-6.1-terra | P1–3 | 9 | 9 | 9 | 0
controls-full-20261207T1328 | gpt-6.1-terra | P4–10 | 21 | 21 | 21 | 0
controls-full-20261207T1328 | gpt-6.1-terra | P11–16 | 18 | 18 | 18 | 0
scored-20261202T1858 | TensorFold/Laguna-S-2.1-MLX-4bit | C1–3 | 9 | 9 | 9 | 0
scored-20261202T1858 | TensorFold/Laguna-S-2.1-MLX-4bit | C4–10 | 21 | 18 | 18 | 0
scored-20261202T1858 | TensorFold/Laguna-S-2.1-MLX-4bit | C11–16 | 18 | 5 | 5 | 0
scored-20261202T1858 | TensorFold/Laguna-S-2.1-MLX-4bit | P1–3 | 9 | 9 | 9 | 0
scored-20261202T1858 | TensorFold/Laguna-S-2.1-MLX-4bit | P4–10 | 21 | 13 | 13 | 0
scored-20261202T1858 | TensorFold/Laguna-S-2.1-MLX-4bit | P11–16 | 18 | 6 | 6 | 0
scored-20261202T1858 | inkling-2-mini | C1–3 | 9 | 9 | 9 | 0
scored-20261202T1858 | inkling-2-mini | C4–10 | 21 | 16 | 21 | 0
scored-20261202T1858 | inkling-2-mini | C11–16 | 18 | 4 | 4 | 0
scored-20261202T1858 | inkling-2-mini | P1–3 | 9 | 9 | 9 | 0
scored-20261202T1858 | inkling-2-mini | P4–10 | 21 | 21 | 21 | 0
scored-20261202T1858 | inkling-2-mini | P11–16 | 18 | 16 | 16 | 0
scored-20261202T1858 | mlx-community/KAT-Coder-V2.5-Dev-OptiQ-4bit | C1–3 | 9 | 9 | 9 | 0
scored-20261202T1858 | mlx-community/KAT-Coder-V2.5-Dev-OptiQ-4bit | C4–10 | 21 | 11 | 11 | 0
scored-20261202T1858 | mlx-community/KAT-Coder-V2.5-Dev-OptiQ-4bit | C11–16 | 18 | 8 | 8 | 0
scored-20261202T1858 | mlx-community/KAT-Coder-V2.5-Dev-OptiQ-4bit | P1–3 | 9 | 9 | 9 | 0
scored-20261202T1858 | mlx-community/KAT-Coder-V2.5-Dev-OptiQ-4bit | P4–10 | 21 | 17 | 17 | 0
scored-20261202T1858 | mlx-community/KAT-Coder-V2.5-Dev-OptiQ-4bit | P11–16 | 18 | 4 | 4 | 0
scored-20261202T1858 | mlx-community/Qwen3.8-27B-4bit | C1–3 | 9 | 9 | 9 | 0
scored-20261202T1858 | mlx-community/Qwen3.8-27B-4bit | C4–10 | 21 | 14 | 20 | 1
scored-20261202T1858 | mlx-community/Qwen3.8-27B-4bit | C11–16 | 18 | 16 | 16 | 0
scored-20261202T1858 | mlx-community/Qwen3.8-27B-4bit | P1–3 | 9 | 9 | 9 | 0
scored-20261202T1858 | mlx-community/Qwen3.8-27B-4bit | P4–10 | 21 | 21 | 21 | 0
scored-20261202T1858 | mlx-community/Qwen3.8-27B-4bit | P11–16 | 18 | 14 | 14 | 0
scored-20261202T1858 | mlx-community/gemma-4-31b-it-4bit | C1–3 | 9 | 7 | 7 | 0
scored-20261202T1858 | mlx-community/gemma-4-31b-it-4bit | C4–10 | 21 | 4 | 12 | 9
scored-20261202T1858 | mlx-community/gemma-4-31b-it-4bit | C11–16 | 18 | 5 | 5 | 0
scored-20261202T1858 | mlx-community/gemma-4-31b-it-4bit | P1–3 | 9 | 9 | 9 | 0
scored-20261202T1858 | mlx-community/gemma-4-31b-it-4bit | P4–10 | 21 | 21 | 21 | 0
scored-20261202T1858 | mlx-community/gemma-4-31b-it-4bit | P11–16 | 18 | 18 | 18 | 0
scored-20261202T1858 | qwen3.8-flash-next:125b-mlx | C1–3 | 9 | 7 | 7 | 0
scored-20261202T1858 | qwen3.8-flash-next:125b-mlx | C4–10 | 21 | 18 | 18 | 0
scored-20261202T1858 | qwen3.8-flash-next:125b-mlx | C11–16 | 18 | 15 | 15 | 0
scored-20261202T1858 | qwen3.8-flash-next:125b-mlx | P1–3 | 9 | 9 | 9 | 0
scored-20261202T1858 | qwen3.8-flash-next:125b-mlx | P4–10 | 21 | 12 | 12 | 0
scored-20261202T1858 | qwen3.8-flash-next:125b-mlx | P11–16 | 18 | 4 | 4 | 0

Rerun list (run | model | cell):
scored-20261202T1858 | mlx-community/Qwen3.8-27B-4bit | scored-20261202T1858:mlx-community/Qwen3.8-27B-4bit:C10:1
scored-20261202T1858 | mlx-community/gemma-4-31b-it-4bit | scored-20261202T1858:mlx-community/gemma-4-31b-it-4bit:C6:1
scored-20261202T1858 | mlx-community/gemma-4-31b-it-4bit | scored-20261202T1858:mlx-community/gemma-4-31b-it-4bit:C8:1
scored-20261202T1858 | mlx-community/gemma-4-31b-it-4bit | scored-20261202T1858:mlx-community/gemma-4-31b-it-4bit:C10:1
scored-20261202T1858 | mlx-community/gemma-4-31b-it-4bit | scored-20261202T1858:mlx-community/gemma-4-31b-it-4bit:C6:2
scored-20261202T1858 | mlx-community/gemma-4-31b-it-4bit | scored-20261202T1858:mlx-community/gemma-4-31b-it-4bit:C8:2
scored-20261202T1858 | mlx-community/gemma-4-31b-it-4bit | scored-20261202T1858:mlx-community/gemma-4-31b-it-4bit:C10:2
scored-20261202T1858 | mlx-community/gemma-4-31b-it-4bit | scored-20261202T1858:mlx-community/gemma-4-31b-it-4bit:C6:3
scored-20261202T1858 | mlx-community/gemma-4-31b-it-4bit | scored-20261202T1858:mlx-community/gemma-4-31b-it-4bit:C9:3
scored-20261202T1858 | mlx-community/gemma-4-31b-it-4bit | scored-20261202T1858:mlx-community/gemma-4-31b-it-4bit:C10:3
