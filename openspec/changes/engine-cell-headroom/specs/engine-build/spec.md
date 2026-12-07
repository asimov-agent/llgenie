## ADDED Requirements

### Requirement: Each producer cell gets a disk floor derived from its base image

The engine-build lane SHALL compute the headroom floor per cell from the cell's committed base image, not from one flat number shared by every cell. A base that ships a multi-GB baked tree SHALL get the oversized floor; a cell that builds from a small base SHALL keep the built-from-source floor.

#### Scenario: An oversized prebuilt base gets the oversized floor

- **Given** `containers/engines/params/tensorrt-llm.json` pins base `nvcr.io/nvidia/tensorrt-llm/release:1.3.0`
- **When** `make engine-headroom-report` derives the cell's floor
- **Then** the cell is classified `oversized-prebuilt` with `floor_gb=60`

#### Scenario: A cell built from a small base keeps the source floor

- **Given** a cell whose base is `ubuntu:24.04`
- **When** the headroom census is derived
- **Then** the cell is classified `built-from-source` with `floor_gb=30`

#### Scenario: A cell with no declared base is a finding

- **Given** a params file whose variant declares no base image
- **When** `make check-engine-headroom` runs
- **Then** the gate prints a `no-base` finding naming the cell and exits 1

### Requirement: A cell is placed only on a runner the lane has proven exists

The lane SHALL name, per matrix cell, the runner it runs on. A larger runner MAY be selected for oversized cells only when the organisation's runner list actually contains it; otherwise the cell keeps `ubuntu-latest`. No cell may be dispatched to a label the lane has not observed.

#### Scenario: No larger runner is provisioned

- **Given** the org runner probe returns no `ubuntu-4x`
- **When** the headroom module picks the runner for an oversized cell
- **Then** the label is `ubuntu-latest` and the cell still runs

#### Scenario: A larger runner is provisioned

- **Given** the probe returns `ubuntu-4x`
- **When** the headroom module picks the runner for an oversized cell
- **Then** the label is `ubuntu-4x`

### Requirement: An oversized cell's local build is routed to the docker driver

A producer cell whose base image ships a multi-GB baked tree SHALL build locally on the `docker` driver rather than the `docker-container` driver, because the container driver's local `--load` path writes the image as a tar and unpacks it into the daemon on top of the builder's own store - about three times the image. A build that pushes SHALL keep the cache-capable driver, since a push streams layers to the registry and never pays that cost.

#### Scenario: The tensorrt-llm cuda cell builds without the export+load copy

- **Given** `containers/engines/params/tensorrt-llm.json` pins base `nvcr.io/nvidia/tensorrt-llm/release:1.3.0` (measured 16.40 GiB compressed over 83 layers)
- **When** `scripts.engine_image.build` runs that cell with `push=False`
- **Then** the build is dispatched with `no_cache_export=True` and no `--cache-from`/`--cache-to` is passed

#### Scenario: A pushed oversized build still uses the registry cache

- **Given** the same tensorrt-llm cuda cell
- **When** it builds with `push=True`
- **Then** `no_cache_export` is False and the cache-capable driver is used

#### Scenario: A cell on a small base keeps the cache-capable driver

- **Given** a cell whose base is `nvidia/cuda:13.0.2-devel-ubuntu24.04`
- **When** its local build route is derived
- **Then** the driver is `docker-container`

### Requirement: A capacity failure is reported as a capacity finding

When a producer cell's build dies from runner disk exhaustion, the job output SHALL carry an explicit capacity finding — the free-space measurement and the cell's floor — rather than an empty log a reviewer cannot read.

#### Scenario: The build runs out of disk

- **Given** a build step whose output contains `no space left on device`
- **When** the job's post-build capacity step runs on failure
- **Then** the output prints a `capacity` line naming the engine, the variant, the measured free GiB and the cell's floor

#### Scenario: The headroom step fails fast below the floor

- **Given** a cell whose measured free disk is below its derived floor
- **When** the Disk headroom step runs
- **Then** the step prints the `df` line and exits 1 before the build writes any layers
