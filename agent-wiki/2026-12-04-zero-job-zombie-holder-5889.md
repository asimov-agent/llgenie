# A zero-job sibling is not a concurrency holder (#5889)

**Issue:** [#5889](https://github.com/asimov-agent/llgenie/issues/5889)
**OpenSpec change:** `zero-job-zombie-holder` (capability `ci-run-monitoring`)

## What was verified

On 2026-12-04, `make -s check-zero-job-pending MINUTES=30` printed the benign line while eight
`engine-build` dispatches created 10:04:13Z–10:07:46Z sat `pending` with an empty jobs array for
78+ minutes. The #1704 discriminator exempted them because *some* same-workflow run was
`in_progress` — runs `47301348492`, `47301503725` and `47277262553` held the group on paper while
their rows were frozen at 08:52:40Z, 09:05:19Z and 10:03:02Z with zero jobs.

`scripts/check_zero_job_pending.py` now decides holder-ness per sibling:

- `_instantiated_jobs(repo, rid, cache)` reads `gh run view --json jobs` once per run id and caches
  the array length (the honest total — the payload has no `total_count` key, measured 2026-11-06).
- `_sibling_is_holder()` returns True only if the sibling instantiated a job **or** is younger than
  the threshold. A zero-job sibling frozen past the threshold is a zombie and holds nothing.
- The verdict line names the siblings that were looked through as holders, so a green scan says why
  nothing was queueing.

Negative control, same storm snapshot replayed against `origin/main` and this tree:

| tree | queued-behind | stranded | holders named |
|---|---|---|---|
| `origin/main` | 4 | 3 | — |
| this change | 0 | 7 | 47277262553, 47301348492, 47301503725 |

The four dispatches the old code called "queueing" are now findings.

## Decisions

- **Freshness, not just job count.** `47301348492` was frozen at 08:52:40Z during the storm and
  carried 15 jobs by 11:44Z. A young zero-job sibling is queueing, and treating it as dead would
  re-create the six false positives (#1473/#1536/#1569/#1699/#1700/#1701) the discriminator exists
  to suppress. Only a sibling frozen longer than the threshold is a zombie.
- **The zombie is itself a candidate.** An `in_progress` run past the threshold with zero jobs is
  reported like any other #1410 stall, so `--cancel-stranded` clears the holder and lets the queue
  drain.

## Current status

`tests/test_check_zero_job_pending.py`: 33 passed. `make -s check-zero-job-pending MINUTES=30` rc=0
on the live board (22 runs scanned, 15 queued-behind behind siblings that had jobs, 0 stranded),
`make lint` green on this tree.
