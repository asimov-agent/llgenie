# Frozen reaper orphan reclamation (#3142)

## Why

A `pull_request` run whose PR has been closed/merged, or whose head branch was deleted, still holds a concurrency slot forever: the reaper required an open PR and the failure reactor required a conclusion.

## What changes

The reaper still uses the unchanged 90m grace and non-advancing threshold, but applies them to PR-origin events. Orphaned PR runs are reclaimed after posting durable evidence to an issue (run id, timestamps, head, "PR no longer resolvable"). Push/schedule/dispatch, advancing and young runs remain excluded.

## Capabilities

- PR-event classification instead of open-PR-only.
- Durable issue evidence before cancel (dedupe by run id, new issue otherwise).
- Subset regressions that keep every existing exclusion.

## Impact

Orphaned frozen runs no longer wedge concurrency slots; no verdict logic or threshold changes.
