# ci(engines): sweep the published cells the fleet gate never reaches

Issue: [#5873](https://github.com/asimov-agent/llgenie/issues/5873)

## Why

The weekly engine lane rebuilds only the engine it bumps, and the fleet gate that
would otherwise catch a published-but-aging cell stopped sweeping the fleet. Two
defects meet:

1. `scripts/check_engine_pins_published.py::main()` routes `--all` only to
   `check-sources`. `make check-engine-pins-published ALL=1` — the fleet gate in
   `registry-liveness.yml` and the source of the `[select]` dispatch contract — now
   falls through to the repin diff. On a scheduled run nothing is repinned, so the
   gate prints "no engine this change repins; nothing to check" and exits 0.
   Measured: run `47282719087` (head `606164eb66`) printed the 29-cell committed
   sweep; run `47288163186` (head `c02cded8db`, the git-ref-pin lane) printed the
   vacuous line and `fleet_rc=0`. A gate that checks nothing can never dispatch a
   rebuild.
2. Even with the sweep restored, the gate asks only "is this tag published?". A cell
   published 45 days ago answers yes forever. Its distro packages never get
   refreshed, so the advisories filed against it can only clear by a rebuild — and
   nothing rebuilds it (issue #5871's 44 Go advisories against `agent:latest` are the
   same shape).

## What Changes

- `main()` routes `--all` for the `check` command to `check_committed()`, restoring
  the #2190 fleet sweep that `c02cded8d` dropped.
- The committed sweep gains a **publish-age census**: for every resolved cell it reads
  the GHCR version index for that package, finds the version carrying the exact tag,
  and reports how old it is. The census prints one line naming the oldest cell, and
  names every cell outside the window with an `[aged] <engine> <variant> <tag-suffix>`
  contract line shaped exactly like `[select]` (#2561).
- Age is **report-only**. An aged cell is published, so the gate stays green: only a
  manifest-unknown reddens it. A gate that reddens on age would turn a scheduled run
  red for a fact no lane can fix in that run.
- The freshness window is the publish artifact retention: `PUBLISH_FRESHNESS_DAYS = 30`,
  asserted in a test against `retention-days: 30` in `engine-build.yml`, so the walk
  bound (#5866) and the age probe cannot disagree about what "fresh" means.
- The census is opt-in via `ENGINE_PINS_AGE`. Only `registry-liveness` sets it, so no
  other lane pays the extra registry reads and no other lane's semantics change.
- `registry-liveness.yml` parses `[aged]` **before** its green exit (an aged cell is
  published, so the early exit would drop it), and dispatches a coalesced
  `push=true` engine-build sweep for those cells. The sweep shares one
  `dispatch_sweep()` shell function with the #2579 publish-gap sweep so the two cannot
  drift, inherits the #2592 publisher guards, and is bounded by
  `AGE_SWEEP_COOLDOWN_DAYS = 7` because the lane fires three times a day.

## Benefits

- The fleet gate means what its help text says again: every committed cell is
  verified, and a publish gap reds the scheduled run instead of being filed and
  swallowed.
- Aging published cells become visible and actionable: the lane names them and
  rebuilds them, so the advisories filed against them can actually clear.
- No lane gets slower or redder for a fact it cannot act on.
