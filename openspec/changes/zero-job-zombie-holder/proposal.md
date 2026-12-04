# Proposal: zero-job-pending must not treat a zero-job run as a concurrency holder

## Why

`make check-zero-job-pending` reported `no run has been pending/queued longer than 30 minutes with zero jobs` (rc=0) on 2026-12-04 while **eight** `engine-build` dispatches created 10:04:13Z–10:07:46Z sat `pending` with **zero jobs** for 78+ minutes. Measured at 11:25Z:

- `47301348492` — `in_progress`, `updated_at` frozen at 08:52:40Z, zero jobs.
- `47301503725` — `in_progress`, frozen since 09:05:19Z, zero jobs.
- `47277262553` — `in_progress`, frozen since 10:03:02Z, zero jobs.

The #1704 discriminator excludes a queued run as "queueing, not stranded" when **any** same-workflow run is `in_progress`. A run that never received a runner stays `in_progress` forever with `updated_at` frozen — it is not holding the group, it is a zombie. Everything queued behind it is therefore stranded, invisible to the gate, and never cleared: the fleet never publishes, `make security-scan-coverage` stays 19/27, and each cron wave adds more queued runs. Twelve queued runs were cancelled in one 12-second sweep at 10:03:36–10:03:48Z by the same monitor's `--cancel-stranded` leg, which is what freed the group for the next wave — the queue never drains on its own.

## What changes

- A run counts as a concurrency **holder** if it has **instantiated at least one job**, or if it is still **fresh** (younger than the threshold). A zero-job `in_progress` sibling whose row has been frozen past the threshold is a zombie, not a holder. The freshness arm is deliberate: run `47301348492`, frozen at 08:52:40Z when the storm was measured, had 15 jobs by 11:44Z — a young zero-job sibling is queueing, and calling it dead is the #1704 false-positive class the discriminator exists to stop.
- A queued/pending run behind a zombie is classified **stranded** like any other #1410 case: it is named, and with `--cancel-stranded` the zombie holding the group is cancelled so the queue can drain.
- The job count is read once per run id and cached, so the holder test costs no extra round-trips for runs already classified.
- The report names the zombies it cleared as holders, so a green verdict is no longer silent about the runs that were blocking the queue.

## Not covered

- GitHub's `concurrency.queue` semantics for `engine-build.yml` (`queue: max`) are not changed here; the workflow keeps its group and `cancel-in-progress: false`.
