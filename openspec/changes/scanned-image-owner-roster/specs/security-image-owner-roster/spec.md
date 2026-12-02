# Spec delta: security-image-owner-roster

## ADDED Requirements

### Requirement: every published engine x variant cell has an owner entry

`containers/scanned-images.json` MUST carry an `owners` roster with one `{engine, variant, owner}` entry for every engine x variant cell that `make engine-build-matrix` includes, and each `owner` MUST name a file in the repository that publishes that image. The `images` scan allow-list MUST keep its existing meaning: entries there are the images the daily lane scans itself, and coverage (issue #3157) is still measured as published cells covered by allow-list entries plus publish artifacts.

#### Scenario: a matrix cell with no owner entry

- **Given** a published matrix cell that has no entry in the `owners` roster
- **When** `make check-scanned-roster` runs
- **Then** the target exits non-zero and names the missing `engine/variant` cell

#### Scenario: an owner entry names a file that does not exist

- **Given** an `owners` entry whose `owner` path is not in the repository
- **When** `make check-scanned-roster` runs
- **Then** the target exits non-zero and names that entry

### Requirement: a publish-time finding names the file that can fix it

`scripts/security_scan.py::image_owner` MUST return an entry with a non-empty `owner` for a ref whose engine+variant pair is in the `owners` roster, even when the ref is not in the `images` allow-list, and MUST still resolve `images` entries through the current pinned tag first.

#### Scenario: a finding in a publish-scanned image

- **Given** a finding reported against `surogate:3b8d8789-f617e205-cuda`, which is not in the scan allow-list
- **When** `image_owner` is asked for that ref
- **Then** the returned entry names `containers/engines/dockerfiles/surogate/Dockerfile.cuda`

#### Scenario: the allow-list entry still wins

- **Given** a ref that is both in `images` and in `owners`
- **When** `image_owner` is asked for that ref
- **Then** the `images` entry is returned

### Requirement: naming a published engine tag is not a secret

The secret scanner MUST NOT red on the tag of a published engine image: a value of the form `<8 hex>-<8 hex>-<variant>` (the source commit block, the build block and the variant, as in `freetoken:94938a6a-09b4bc0a-rocm`) is a build stamp, and `.gitleaks.toml` MUST allowlist exactly that shape. The allowlist MUST NOT excuse a value that carries a provider prefix (`ghp_`, `github_pat_`, `sk-`).

#### Scenario: a roster entry names a published tag

- **Given** a repository file that cites `freetoken:94938a6a-09b4bc0a-rocm` as the ref of a scanned image
- **When** `make secret-scan` runs
- **Then** the target exits zero

#### Scenario: a live-shaped key is still caught

- **Given** a value that carries a provider prefix
- **When** the allowlist regexes are applied to it
- **Then** none of them match it
