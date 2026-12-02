# CI image pulls retry a blip and name it honestly (#5017, PR #5019)

**Issue:** #5017. **PR:** #5019. **OpenSpec change:** `ci-pull-transport-retry`.

## Problem, measured

Main CI run 46942481390 (head `ef45e6e87f4b8bb57707d1e62cb4a8cfd9b695fe`, 2026-12-02T18:38:14Z)
went red on `linux / unit`, `linux / top-tier (run)` and `linux / install`. Each died at
`make test-env` (`mk/tests.mk:12`) via `make ci-install` (`mk/ci.mk:42`) with:

```
[ci-images] ghcr.io/asimov-agent/llgenie/test:faff8524969c is not published: the ci-images job
publishes it (make publish-ci-images); CI jobs never build a CI image
```

The `ci-images` job of the same run had inspected that exact tag and said it was already
published, and `linux / cpu-health` (18:39:18Z) and `linux / lint` (18:39:23Z) pulled the same
tag successfully minutes before the three failures. The tag existed; the pull did not survive a
registry blip.

## Decision

`scripts/ci_images.py` now separates "the registry has the tag" from "the pull failed":

- `pull_with_retry()` attempts the pull up to `CI_IMAGE_PULL_ATTEMPTS` (default 3) times with
  `CI_IMAGE_PULL_BACKOFF` (default 2.0 s, doubling per attempt). A malformed knob warns and
  falls back to the default.
- When every attempt fails, `published(r)` decides the verdict: a resolvable manifest prints
  `UNREACHABLE <ref>: ... a transport failure, not a publish gap (issue #5017)` and exits 1; an
  absent manifest keeps the `is not published` contract, so the issue #2518 deferral still fires
  for a `pull_request` run whose tag is genuinely missing.
- `ensure()` (the dev-host path) uses the same loop, so one blip does not trigger a local build.

The retry knobs are the same shape as the engine-pin probe knobs from issue #5014; hermetic
tests set `CI_IMAGE_PULL_BACKOFF=0` so retries never sleep.

## Status

Implemented on `fix/ci-pull-transport-retry`; the hermetic `docker` stub gained a `pull_flaky`
argument that fails the first N pulls and then answers. A registry blip is red only when it
persists, and then it is red with the right name.
