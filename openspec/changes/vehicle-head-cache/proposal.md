## Why

`make audit-ticks` re-crawls the whole corpus on every run: ~2,647 closed issues paged, then one `gh api repos/<repo>/commits/<head>/check-runs` call for **every** closing PR head — thousands of requests per run, with no memory of what the previous run already measured. That is the dominant cost of the sweep and it makes the audit CI-hostile: the same verdict is recomputed from scratch each time, and nothing in the output says *when* the numbers were measured.

Issue #5912 asks for the missing memory layer: a per-head record the next run can read, re-measured only when the head actually changed.

## What Changes

- The vehicle leg writes a **per-head record** (`audit-out/vehicle-cache.json`, schema `vehicle-cache/1`) keyed by head sha: the closing PR number, the newest check-run id seen, the check set, and the measurement date.
- A later run reads that record **without querying GitHub** for a head that is unchanged and inside the TTL (default 6 h, `--cache-ttl-hours`).
- A head is re-read when its key moves: the closing PR differs, the head sha is new (rebases and amends produce new heads), the TTL has expired, or the record was an unreadable measurement.
- `audit` prints the cache age alongside the counts, so a stale-looking verdict can be identified: `vehicle heads: N reused from cache, M read anew (cache audit-out/vehicle-cache.json written <utc>, TTL 6.0h)`.
- The counting method string names the cache so the roster records how the denominator was produced.

## Impact

The sweep stops re-reading the same head every run. Cost scales with heads that *changed* rather than with the size of the corpus, which is what makes the audit runnable on a schedule without hammering the GitHub API.
