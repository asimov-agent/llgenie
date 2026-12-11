# Phantom CI runs are batch-retired in one record, not one issue per run (issue #6547)

## What was verified against the spec (`openspec/changes/zombie-retirement-batch/`)

- **The storm was measured, not assumed.** On 2026-12-08 one scan of `scripts/check_zero_job_pending.py`
  filed 27 issues (#6516–#6542), each a single run: title `run <id> confirmed concluded per the cancel
  API — zombie-retired`, body seeded with `<!-- zero-job-zombie-retired: run <id> -->`. That is the
  exact shape issue #2600 was written to stop.
- **One umbrella, one row per run.** `batch_retirement_issue(repo)` searches open issues for the
  `zero-job-retirement-batch` marker and returns it; `file_retirement_batch(repo, rows)` appends only
  the runs whose marker is not already in that body, and creates the umbrella only when none exists.
  `_retirement_row(r)` renders one line per run carrying the same per-run marker, so the dedupe memory
  is unchanged.
- **The gate still means what it meant.** The main loop now collects `to_retire` and calls the batch
  once; `n_retired` counts the runs that are on record after the call, so "all confirmed" still exits 0
  and a failed batch write still exits 3 with the failure named.
- **Tests pin the new shape.** `tests/test_check_zero_job_pending.py` — 36 pass: the retired title now
  reads "batch-retired", the body must start with `<!-- zero-job-retirement-batch -->`, and the
  failure assertion reads `retirement batch issue failed`.
- **The producer is registered.** `("scripts/check_zero_job_pending.py", "file_retirement_batch")` is
  in `scripts/issue_body.py::PRODUCERS`, so `make check-issue-bodies` reads the body from `render` and
  fails any hand-built version.

## Live state

The 27 single-run issues are closed as `duplicate` of #6547, each with a comment pointing at the
umbrella. No dedupe memory is lost: `zombie_retired_run_ids()` reads markers from open **and** closed
issues.

## Decisions

- Retirement is a record, not a queue action: the monitor never reruns a phantom run, it writes the
  row and moves on (AGENTS.md: no queue-pumping).
- The batch body is appended with a REST `PATCH` rather than recreated, so a reviewer's edits to the
  umbrella survive a later scan.

Related record: [[2026-12-04-zero-job-zombie-holder-5889]]
