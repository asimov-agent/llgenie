## Why

`scripts/ci_images.py::published()` asks the registry once with `docker buildx imagetools inspect`
and reads *any* non-zero return code as "the tag is not published". A lookup that dies on a
transport error — a refused connection, a timeout, a 5xx — is not an answer about the tag, yet it
is reported as a publish gap. That is the unclassified half of issue #5017: the pull now retries,
but the deciding lookup still answers with a single, unclassified call. Main CI run 46942481390
showed the cost: three jobs red on `test:faff8524969c` while the tag was on the registry.

## What Changes

- The manifest lookup is **classified**: the registry's own `not found` / `manifest unknown`
  answer is absence; a transport-shaped failure is *unreachable* and gets retried a bounded
  number of times before a verdict.
- An exhausted pull whose lookup also never answers reports `UNREACHABLE ... registry unreachable`
  and exits 1 — it never says the tag "is not published", and it never builds.
- The retry knobs are shared with the pull (`CI_IMAGE_PULL_ATTEMPTS`, `CI_IMAGE_PULL_BACKOFF`), so
  one knob set governs both registry calls in a job.

## Not covered

- The engine-pin probe already carries this classification (issue #5014); nothing changes there.
