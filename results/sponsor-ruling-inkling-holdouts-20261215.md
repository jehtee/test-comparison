# Sponsor ruling: inkling candidate 6 holdouts (2026-12-15)

Pass condition not met: 2 of 4 holdouts did not pass. setups.json stays unchanged, which is correct.

| Cell | Ruling |
|---|---|
| planning-small, planning-large | pass; thinking engaged (1080, 5466 chars) |
| coding-small, coding-large | **test fault**: `symlink in external path: /var`. The holdout launcher ran without a canonical TMPDIR, so isolation rejected macOS's `/var` symlink. No model evidence was graded. |

This is a known failure (LESSONS: "Injected workspace tests need a canonical scratch TMPDIR"). The caller-side rule was missed by a new launcher, so the fix moves into the shared `comparison` package: it sets TMPDIR to the canonical scratch dir whenever TMPDIR is unset or crosses a symlink. Then the two coding holdouts are redone. The planning passes stand because the cells are independent.

/api/ps context 65536: verified.
