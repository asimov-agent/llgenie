# The CI image manifest lookup classifies its own answer (#5018)

**Issue:** #5018. **PR:** #5020. **OpenSpec change:** `ci-images-lookup-classification`.

## Problem, measured

Issue #5017 retried the pull, but the verdict still rested on `published()`, a single
`docker buildx imagetools inspect` whose only reading of a non-zero exit was "the tag is not
published". The two failure shapes the CLI produces are different, measured on this host
(2026-12-02):

```
$ docker buildx imagetools inspect ghcr.io/asimov-agent/llgenie/test:abcabc
ERROR: ghcr.io/asimov-agent/llgenie/test:abcabc: not found          # an answer about the tag
$ docker buildx imagetools inspect 127.0.0.1:5000/llgenie/test:abc
ERROR: failed to do request: Head "...": dial tcp ...: connection refused   # no answer at all
```

A blip that hit both the pull and the lookup in the same job would still print
`is not published` for a tag the registry has — the exact failure main CI run 46942481390
reported (issue #5017).

## Decision

`scripts/ci_images.py` now asks the registry and reads the answer:

- `manifest_lookup(r)` returns a tri-state: `True` published, `False` the registry answered that
  the tag is absent, `None` the registry never answered. A transport-shaped failure is retried
  with the pull's knobs (`CI_IMAGE_PULL_ATTEMPTS` default 3, `CI_IMAGE_PULL_BACKOFF` default 2.0 s,
  doubling), and each retry prints `manifest lookup <ref> failed (attempt i/n)`.
- `published(r)` reports published only when a lookup actually succeeded.
- `pull()` reports `UNREACHABLE ... inconclusive, not a publish gap (issue #5018)` and exits 1 when
  the pull exhausts and the lookup never answers; it never defers to a build and never says the
  tag is missing. `ensure()` builds locally in that case with the same wording.
- The vocabulary is the one issue #5014 established in `scripts/engine_image.py`
  (`MANIFEST_UNKNOWN`, `UNREACHABLE`, `registry_unreachable`). Importing it across the group
  border is declared in `scripts/package-layers.json` (`ci_images -> engine_image`, issue #795),
  so `make check-package-layers` — a step of `make ci-unit` — stays green: one registry
  vocabulary, one stated edge.

## Status

Implemented on `fix/ci-images-inspect-classification`. The hermetic `docker` stub answers an
absent tag the way GHCR does (`ERROR: <ref>: not found`) and takes an `inspect_blip` argument that
fails the first N lookups with the transport line, so all three shapes are covered without a real
registry.
