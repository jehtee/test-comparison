# Sponsor ruling: repeat-pilot coding regrade (2026-12-02)

Evidence: `repeat-pilot-regrade-20261202.json` / `.md`, commit cab4e33.

- **Job pass condition: met.** Checked signatures now come from `api_signatures(level)`, the same source as `contract()`; the C1 regression test passes (31/31); all 96 coding cells regraded with no model rerun; the 79 non-submission-error cells are unchanged. Gemma trial-0112 (C1) now reaches the fixtures.
- **Former submission errors:** gemma C2, C3, C7 and C9 now pass. The rest are **model failures**: their code runs and fails behaviour clauses (gemma C1: 3/6 clauses). The other five models pass the same C1 material, so the floor is not at fault.
- **Pilot pass conditions (sponsor-ruling-pilot-schedule) still fail:** gemma fails C1 (needs every model passing level 1), planning P16 is passed by three models (no top-level pass allowed), and one run projects to 33.6 h, so about 100 h for three runs against 40 h.
- That ruling allows no second resize. Stopped for the owner's decision; no next job.
