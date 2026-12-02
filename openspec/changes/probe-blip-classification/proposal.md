## Why

Issue #5014 gave the fleet gates a classifier for a manifest probe: a registry that
answered 404 means the tag is absent, anything else means the registry could not be
reached. Three probe call sites were left outside that classifier, and they still read
"a blip" as "not published":

- `scripts/engine_build_trigger.py::_published()` calls `engine_image._digest_http`
  directly, so a dropped connection re-dispatches a cell that is already published into
  the `engine-build-push` FIFO (the waste #2892 exists to remove).
- `scripts/engine_alias_move.py` verifies a moved alias with `_digest_http`; a blip
  after a successful PUT reports the move as failed.
- `scripts/install_engine_launchers.py::wait_published()` probes with `_digest_http` and
  prints every failure as `NOT FOUND`, so an unreachable registry is reported as a
  publish gap.

## What Changes

- Every probe in those three sites goes through `engine_image.probe_digest`, the
  retrying classifier the fleet gates already use, so a transport failure is retried
  (`ENGINE_PROBE_ATTEMPTS` / `ENGINE_PROBE_BACKOFF`) before any verdict.
- `_published()` becomes tri-state: published, absent, or inconclusive. An inconclusive
  probe dispatches nothing — the cell is left alone rather than re-queued.
- `move_alias` reports a post-move probe that never answered as `INCONCLUSIVE` naming
  the registry, not as a failed digest check.
- `wait_published` labels a probe failure it could not classify as `UNREACHABLE` rather
  than `NOT FOUND`, keeping the producer-state context of the line.

## Not covered

- The `ci_images` manifest-lookup classification (issue #5018) is a separate lane.
