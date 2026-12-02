## MODIFIED Requirements

### Requirement: the manifest lookup classifies its answer before deciding

`scripts/ci_images.py::manifest_lookup()` SHALL classify a failing `buildx imagetools inspect`
instead of treating every non-zero return code as absence. An answer naming `not found` or
`manifest unknown` SHALL be reported as absence; any other failure SHALL be reported as the
registry being unreachable, retried up to `CI_IMAGE_PULL_ATTEMPTS` times (default 3) with
`CI_IMAGE_PULL_BACKOFF` (default 2.0 s, doubling) between attempts. `published()` SHALL report a
tag as published only when a lookup succeeded.

#### Scenario: a lookup that answers not found is absence, not unreachability

- **WHEN** `buildx imagetools inspect` exits non-zero printing `ERROR: <ref>: not found`
- **THEN** the lookup reports the tag absent on the first attempt and no retry happens

#### Scenario: a lookup that dies on transport is retried

- **WHEN** the first two manifest lookups fail with a transport error and the third answers
- **THEN** the lookup reports the tag published and names the attempt on which it answered

#### Scenario: an exhausted pull with an inconclusive lookup reports UNREACHABLE

- **WHEN** every pull attempt fails and every manifest lookup also fails on transport
- **THEN** the job prints `UNREACHABLE` naming the ref and the registry being unreachable, exits
  non-zero, and never prints `is not published` nor builds an image
