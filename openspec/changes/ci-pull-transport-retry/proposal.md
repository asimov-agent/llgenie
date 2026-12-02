# Proposal: retry a CI image pull and name a transport failure honestly

## Why

Main CI run 46942481390 (head `ef45e6e87f4b8bb57707d1e62cb4a8cfd9b695fe`, 2026-12-02T18:38:14Z)
went red on three jobs — `linux / unit`, `linux / top-tier (run)` and `linux / install` — with the
identical line:

```
[ci-images] ghcr.io/asimov-agent/llgenie/test:faff8524969c is not published: the ci-images job
publishes it (make publish-ci-images); CI jobs never build a CI image
```

The `ci-images` job of the SAME run had already inspected that exact tag and reported
`ghcr.io/asimov-agent/llgenie/test:faff8524969c already published (inputs unchanged): nothing to
build`, and two sibling jobs of the same run (`linux / cpu-health` at 18:39:18Z, `linux / lint` at
18:39:23Z) pulled the same tag successfully minutes before the three failures. So the tag was on
the registry; the pull died on a registry blip, and `scripts/ci_images.py::pull()` reads one failed
`docker pull` as proof the tag does not exist. A push run has no deferral path (issue #2518 limits
the pull-or-build fallback to `pull_request` runs), so the whole run reddens at `make test-env`
(`mk/tests.mk:12`) through `make ci-install` (`mk/ci.mk:42`) and no job in it can verify anything.

This is the same class of bug issue #5014 fixed for the engine pin gates: a transport failure was
reported as a publish gap. There the fix was classification plus bounded retry; the CI image pull
has neither.

## What changes

- `scripts/ci_images.py` retries a failing pull up to a bounded number of attempts (default 3)
  with increasing backoff (default 2 s, then 4 s), tunable via `CI_IMAGE_PULL_ATTEMPTS` /
  `CI_IMAGE_PULL_BACKOFF` so the hermetic tests run without sleeping.
- After the attempts are exhausted, the pull consults the registry manifest once (`published(r)`)
  and reports the failure as whichever it actually is:
  - manifest present -> `UNREACHABLE ... not a publish gap` (exit 1, still red, never green by
    accident), and no local build;
  - manifest absent -> the existing `is not published` message, with the issue #2518 deferral
    unchanged for `pull_request` runs.
- `ensure()` uses the same retry loop, so a dev host does not build locally because of one blip.
