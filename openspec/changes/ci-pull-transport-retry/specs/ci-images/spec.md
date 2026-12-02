## ADDED Requirements

### Requirement: a CI image pull retries a failed pull before judging the tag
`scripts/ci_images.py::pull()` and `ensure()` SHALL retry a failing pull up to a bounded number of
attempts (default 3) with increasing backoff (default 2 s, then 4 s) before reporting a verdict.
The attempt count and backoff SHALL be configurable through `CI_IMAGE_PULL_ATTEMPTS` and
`CI_IMAGE_PULL_BACKOFF`; a malformed value SHALL warn and fall back to the default. A pull that
succeeds on any attempt resolves the image.

#### Scenario: a registry blip recovers on a later attempt
- **WHEN** the first two pulls of the tag fail and the third succeeds
- **THEN** the job proceeds with the pulled image and reports the attempt on which it succeeded

#### Scenario: malformed retry knobs do not break the pull
- **WHEN** `CI_IMAGE_PULL_ATTEMPTS` is not an integer
- **THEN** the pull uses the default attempt count and prints a warning naming the value

### Requirement: an exhausted pull names transport failure, not a publish gap
When every attempt fails, `pull()` SHALL look the tag up on the registry once and report the
failure as the case that actually occurred: an `UNREACHABLE` line naming the ref when the manifest
resolves, and the existing `is not published` line when the manifest is absent. A registry blip
SHALL never be reported as a missing tag, and the pull SHALL still exit non-zero.

#### Scenario: a published tag with failing pulls is unreachable
- **WHEN** every pull attempt fails and `published()` reports the manifest
- **THEN** the job prints an `UNREACHABLE` verdict naming the ref and exits 1 without building an
  image and without claiming the tag is unpublished

#### Scenario: an absent tag still fails as a publish gap
- **WHEN** every pull attempt fails and `published()` reports no manifest on a push run
- **THEN** the job prints the `is not published` verdict and exits 1

#### Scenario: a pull_request run still defers an unpublished tag
- **WHEN** every pull attempt fails, the manifest is absent and `GITHUB_EVENT_NAME` is
  `pull_request`
- **THEN** the run defers the publish (issue #2518) and builds the image from the same Dockerfile
