# Proposal: zero-job-pending-status-coverage

## Why

`make check-zero-job-pending` is the run-level monitor that names a dispatched run which instantiates
zero jobs and sits unrun for hours (issue #1410). Its candidate scan iterates exactly two statuses:

```python
for status in ("queued", "in_progress"):   # scripts/check_zero_job_pending.py:155
```

GitHub reports a stranded dispatch as `pending`, not `queued`. Measured 2026-12-03 at head
`9ba8435c723f`: `gh run list --repo asimov-agent/llgenie --status queued --limit 100` returns 2 rows,
`--status pending --limit 100` returns 40 rows (21 of them `engine-build` dispatches for PR #5013's
head `e8676e4f27a2`, created 2026-12-02T21:00:53Z–2026-12-03T00:02:53Z, up to 6.3 h old, each with
`jobs` empty), and the gate prints `no run has been pending/queued longer than 30 minutes with zero
jobs` with rc=0. The module docstring itself opens "Flag a dispatched run that instantiates ZERO jobs
and sits `pending` far too long" — the very status it never fetches. A monitor that cannot see the
state it is named for cannot fire, so the #1410 class is invisible, and the #1704 queued-behind
discriminator is never applied to the runs it was built for. GitHub issue: #5036.

## What Changes

- `scripts/check_zero_job_pending.py::zero_job_pending_runs` fetches `queued`, `pending` and
  `in_progress` (run ids are deduped by `databaseId`, so a run surfaced by two status filters is
  classified once).
- The #1704 queued-behind skip applies to `pending` as well as `queued`: a zero-job run whose
  (workflow, branch) pair is held by an `in_progress` sibling is waiting its turn, not stranded. A
  `pending` run with no such sibling is the #1410 finding and is reported, filed, and forced RED
  exactly as a `queued` one is.
- The module docstring records the status vocabulary it reads and the measurement behind it.
- The verdict is preceded by a scan summary (runs read, zero-job rows queued-behind, stranded,
  retired) so a green run of the gate is evidence rather than silence.
- `tests/test_check_zero_job_pending.py` gains the two arms the fix must prove: a `pending` zero-job
  run with a free concurrency group IS flagged; a `pending` zero-job run behind an `in_progress`
  sibling is NOT.

## Impact

- Affected specs: none previously required status coverage; this change adds the requirement.
- Affected code: `scripts/check_zero_job_pending.py`, `tests/test_check_zero_job_pending.py`,
  `docs/BOTS.md` (the monitor's described scope), `agent-wiki/`, `CHANGES.md`.
- Affected GitHub state: issue #5036 body synced with this change; the monitor workflow
  (`zero-job-pending-monitor.yml`) is unchanged — it already calls the same make target.
- Not covered: `scripts/queued_run_alarm.py` scans JOB ROWS of runs it reads and has its own status
  vocabulary; whether it needs the same `pending` widening is a separate question with its own
  measurement, filed as its own issue by this change.
