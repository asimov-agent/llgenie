# Sweep verdict carries the queue depth it found and left (issue #5057, PR #PENDING)

## What was verified

The sweep shipped in PR #5058 prints which dispatches it expired but not how deep the producer queue
was. Measured 2026-12-03 15:13Z on `origin/main` (`b489fb76f`), `engine-build` carries 11 `pending`
dispatches, all on the two live heads (`bdf77f21cc` x6 for PR #5013, `965b4586e2` x5 for PR #5048);
the 72 superseded-head dispatches counted at 13:2xZ are no longer in the list. The watchdog clock
(`11 */2 * * *`, added by PR #5054, merged 12:47Z) had produced no run yet — workflow id 403822620,
newest run 2026-11-15T09:58:36Z — so no sweep verdict exists to trend, and the only numbers available
were hand-counted from the runs API.

## Key decisions

- `sweep_dead_heads` returns `(roster, before, after)`. The after-count is a **second read** of the
  run list, never `before - cancelled`: a cancel refused as `already` leaves its row in the list
  (issue #2600), and arithmetic would credit the sweep with clearing depth it did not clear.
- The workflow name is printed in the line (`engine-build queue N queued -> M queued`) so a reviewer
  knows which producer's depth the numbers describe.
- An empty sweep still names the depth it scanned, so a quiet clock pass is evidence rather than
  silence (issue #5036's "a green verdict is a report, not a blank").

## Status

Implemented in `scripts/check_zero_job_pending.py`, tested in `tests/test_check_zero_job_pending.py`
(depth pair asserted, phantom-row arm asserted). The weekly trend read stays open on #5057: AC for
"the pending count stops growing across a week" needs clock passes this change makes readable.
