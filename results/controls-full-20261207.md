# Full controls round — 2026-12-07

Authorized by `sponsor-ruling-controls-smoke3-20261207.md`.

Run: `/Users/sherlock/.hermes/artifacts/test-comparison/controls-full-20261207T1328`.
Source: `scored-20261202T1858/manifest.json`. The fresh run has 192 cells: Sonnet and Terra, planning and coding levels 1–16, three replicates. Each control's 96 task/level/replicate/seed tuples were checked against the scored manifest. Configs use default untuned setups, the shared 300,000 completion-token backstop, existing checks and shared liveness watchdog. Subscription routes and evidence handling are unchanged from the accepted smoke.

Preparation: `TMPDIR=$HOME/.hermes/cache/scratch python3 -m comparison.controls <run-dir> --prepare --scored-source <scored-dir>`.
Resume: `TMPDIR=$HOME/.hermes/cache/scratch python3 -m comparison.controls <run-dir>`. Existing classifications are loaded without rerunning cells or overwriting evidence; any missing journal outcome is reconciled. Pause at a classified cell boundary after worker exit; this is not an automatic daily-cap scheduler or mid-cell checkpoint.

Verification: `python3 -m unittest discover -s tests -q` with canonical scratch TMPDIR: 176 tests passed. The added resume regression covers a mixed classified/unclassified roster, missing journal outcome, retained measurements and a second no-work relaunch.

The page retains separate unranked control rows beside local models, with per-family three-replicate median and spread when complete. The detail heading distinguishes a full round from smoke. Per-cell evidence retains init/identity, route, token samples and wall seconds. Completion acceptance remains pending: all 192 classifications must be pass or model_failure, with zero test faults.

The first preparation timed out before writing a manifest; its unlaunched partial directory `controls-full-20261207T132410` is not the run above. No smoke directory was reused.
