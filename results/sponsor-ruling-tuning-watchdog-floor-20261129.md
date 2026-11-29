# Sponsor ruling: step 4, watchdog floor job (2026-11-29)

Pass condition not met: suite red, nothing committed, tuning not relaunched.

- The failure is in the new regression test, not the runner fix: it enqueues two cells into the same runner within one test method ("queue already initialized"). Test-harness fault; no model involved.
- The runner diff adds two mechanisms: a static floor (3 × poll) and a per-sample re-widening from measured gaps. The ruling asked for one. The re-widening is unbounded (one slow sample widens every phase for the rest of the attempt) and is dropped.

Next job: keep only the static floor; split the test into two methods, each on the fresh runner from setUp; suite green; commit; relaunch tuning.
