## ADDED Requirements

### Requirement: Every shared base image builds on a digest-pinned upstream ref

The generated base Dockerfiles (`containers/engines/base/Dockerfile.<backend>`) SHALL
build on an upstream ref pinned to the registry digest recorded in
`containers/base-pins.json`, so the apt snapshot a base carries is a named, reproducible
digest rather than a floating tag. A base ref with no pin SHALL render bare, and the
`check-base-pins` gate SHALL fail when any `DEFAULT_BASE` ref lacks a pin.

#### Scenario: A pinned base renders with its digest

- **WHEN** `containers/base-pins.json` pins `ubuntu:24.04` to a `sha256:` digest
- **THEN** `render_base_dockerfile("cpu")` contains `FROM ubuntu:24.04@<digest>`
- **AND** the base tag (`sha256(rendered Dockerfile)[:10]`) differs from the tag rendered
  without the pin

#### Scenario: An unpinned base ref fails the gate

- **WHEN** a `DEFAULT_BASE` ref has no entry in `containers/base-pins.json`
- **THEN** `make check-base-pins` exits non-zero and names that ref

#### Scenario: A malformed pin is not used

- **WHEN** a pin's value is not a 64-hex sha256 digest
- **THEN** the ref renders bare and `make check-base-pins` exits non-zero

### Requirement: The pins are refreshable from the registry

`make refresh-base-pins` SHALL resolve each base ref's digest from the registry that
serves it (GHCR directly; Docker Hub through its anonymous pull token) and write the
result to `containers/base-pins.json`. A ref whose registry cannot answer SHALL keep its
previously committed pin rather than lose it.

#### Scenario: A refreshed pin moves the base tag

- **WHEN** `refresh-base-pins` writes a digest for `ubuntu:24.04`
- **THEN** the rendered base Dockerfile carries that digest and `base_tag("cpu")` changes
