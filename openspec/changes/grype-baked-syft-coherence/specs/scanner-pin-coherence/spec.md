# Spec: scanner pin coherence

## ADDED Requirements

### Requirement: every baked tool ARG matches the authoritative pin

The scanner-image gate SHALL compare every baked `ARG <TOOL>_VERSION=<version>` found in any
scanner Dockerfile against that tool's authoritative `version` in
`containers/scanners/digests.json` whenever `<TOOL>` names a scanner the gate knows. A baked ARG
that disagrees with the recorded pin SHALL fail the gate, naming the Dockerfile, the ARG, the
baked version and the recorded version. The comparison SHALL be a subset check over the baked
ARGs that name known tools: it SHALL NOT require a fixed set of ARGs in any Dockerfile, so adding
a new scanner or a new baked tool needs no edit to this rule.

#### Scenario: the real tree is coherent

- **Given** the committed scanner Dockerfiles and `containers/scanners/digests.json`,
- **when** `python3 scripts/scanner_image.py check` runs,
- **then** it exits 0 with no coherence problem, and in particular grype's baked
  `ARG SYFT_VERSION=1.57.2-r0` matches the `syft` pin `1.57.2-r0`.

#### Scenario: a stale baked tool reddens the gate

- **Given** a grype Dockerfile whose only change is `ARG SYFT_VERSION=1.57.1-r2`,
- **when** the scanner-image gate reads it,
- **then** it fails with a problem naming grype, `SYFT_VERSION`, the baked `1.57.1-r2` and the
  recorded `1.57.2-r0`.

#### Scenario: an unbaked tool is not asserted

- **Given** a Dockerfile that bakes no `ARG SYFT_VERSION` at all,
- **when** the gate reads it,
- **then** no coherence problem is raised for Syft from that Dockerfile; the check is over the
  ARGs that are present, not an equality demand on a roster.

### Requirement: the published grype image matches the coherent Dockerfile

The grype inventory entry SHALL record the content-hash tag of the Dockerfile that carries the
coherent baked Syft pin and the manifest digest of the image actually published for that tag,
so the integrity pin and the coherence pin describe the same build.

#### Scenario: the new tag is published before the digest is pinned

- **Given** the bumped grype Dockerfile,
- **when** `make scanner-digests` regenerates the inventory and the content-hash image is
  published and pinned,
- **then** `python3 scripts/scanner_image.py check` accepts the grype tag and `image_digest`
  together with the coherent baked ARG.
