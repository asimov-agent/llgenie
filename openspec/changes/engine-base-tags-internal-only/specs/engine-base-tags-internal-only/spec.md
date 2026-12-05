# engine-base-tags-internal-only

## ADDED Requirements

### Requirement: engine base tags are internal build stages, not registry artifacts

The four shared toolchain bases (`cpu`, `cuda`, `rocm`, `vulkan`) are folded into every engine cell build
as an internal buildx stage (`scripts/engine_image.py::_combine_base_stage`, issue #2891). The
`llgenie/base-<backend>:<hash>` name MUST describe that stage and MUST NOT be presented as a tag the CI
engine lane publishes. `scripts/engine_skills.py::render_base_dockerfile` MUST emit a header that names the
internal-stage seam and MUST NOT claim a CI job builds and publishes the base.

WHEN `render_base_dockerfile(backend)` is read
THEN its header names the base as an internal stage folded by `_combine_base_stage` and never claims a CI publish.

#### Scenario: the generated base header tells the truth about the seam

- **Given** any of the four backends `cpu`, `cuda`, `rocm`, `vulkan`
- **When** `render_base_dockerfile(backend)` is rendered
- **Then** the header contains `internal stage` and does not contain `CI: engine-base job`
- **Test:** `tests/test_engine_skills.py::test_base_tags_are_internal_stages_not_published_artifacts`

#### Scenario: the committed base Dockerfiles match the renderer

- **Given** the four committed `containers/engines/base/Dockerfile.<backend>` files
- **When** each is compared to `render_base_dockerfile(backend)`
- **Then** they are byte-identical, header included
- **Test:** `tests/test_engine_skills.py::test_engine_base_upgrades_inherited_debs` (the existing equality assertion, which now carries the corrected header)

### Requirement: no CI lane publishes the engine base tags

No workflow under `.github/workflows/` MAY invoke `build-engine-base` or `engine_image.py build-base`, so
the internal-only decision cannot drift back into an undeclared publish. A unit guard MUST scan the
workflow files and fail on such a call.

WHEN the workflow guard runs over `.github/workflows/*.yml`
THEN no file contains `build-engine-base` and the guard exits 0.

#### Scenario: a workflow that publishes base tags is caught

- **Given** a workflow file that adds a `make build-engine-base` step
- **When** the guard scans `.github/workflows`
- **Then** it reports the file and exits non-zero
- **Test:** `tests/test_engine_skills.py::test_no_ci_lane_publishes_engine_base_tags`

### Requirement: the seam's decision is recorded where a reader looks

`docs/ARCHITECTURE.md` MUST state, in the engine-build paragraph, that base tags are internal-only and
that publishing them is a manual act (`make build-engine-base BACKEND=<b> PUSH=1`), and `mk/engines.mk`'s
`build-engine-base` help line MUST say the same. `make check-engine-pins-published` MUST run green on a
tree with no repin, i.e. it resolves no base tag from the registry.

WHEN `make -s check-engine-pins-published` runs on a tree with no repinned engine
THEN it exits 0 without probing a `llgenie/base-<backend>` tag in the registry

#### Scenario: the pins gate resolves nothing it cannot resolve

- **Given** a tree where no engine tag moved from its base
- **When** `make -s check-engine-pins-published` runs
- **Then** it reports nothing to verify and exits 0
- **Test:** `make -s check-engine-pins-published` -> rc=0 (the gate's own no-op path)
