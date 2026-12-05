## Why

`make audit-ticks` measures every closing PR head once and writes the result to the per-head
cache (issue #5912), but the two downstream legs throw that memory away: `audit-ticks-notes`
renders each supersession note from the roster it was handed, and `audit-ticks-post` decides
what to post by re-reading the issues — neither leg reads the head cache, so the verdicts the
audit worked out are re-derived (or, in a longer sweep, re-fetched) instead of reused.

Issue #5919 asks for the shared memory: the notes and post legs must read the head verdicts
through the same cache the audit leg wrote, so a head is measured once and the sweep stays
internally consistent between its three legs.

## What Changes

- The vehicle leg stores the **derived verdict** with each head record: `judged_reds` (the
  reds inside the judged denominator) and `unjudged` (the reds demoted by the roster).
- `audit-ticks-notes` and `audit-ticks-post` take `--vehicle-cache` and rebuild the vehicle
  verdicts from that file (`cached_vehicle_reds`) instead of re-reading a head.
- The post leg skips an issue whose only finding is a vehicle the cache reports green, and
  prints how many notes it skipped for that reason.
- A head with no cache record yields no verdict: the legs fall back to the roster rows and
  never invent one.
- The two make targets pass the cache path, so the CLI wiring exercises the shared memory.

## Impact

The three legs of the sweep agree by construction: the same head, the same verdict, read from
the same file. Notes and post stop touching GitHub for heads the audit already measured, which
keeps the sweep cheap and its output reproducible run to run.
