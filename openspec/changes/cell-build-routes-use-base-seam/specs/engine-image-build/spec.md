# engine-image-build

## ADDED Requirements

### Requirement: no cell build route hands the container builder an unpublished base tag

`scripts/engine_image.py` MUST guard every Dockerfile text it writes into a build context: if the text
contains a line matching `^\s*FROM\s+llgenie/base-` (the internal, unpublished base tag), the route MUST
raise `SystemExit` naming the route and the offending line instead of invoking the builder. A
registry-qualified `FROM <host>/.../llgenie/base-<backend>:<tag>` reference is a published image and MUST
be allowed. The set of routes the guard covers MUST be named in the module (`CELL_BUILD_ROUTES`) so the
coverage is inspectable.

WHEN a committed cell Dockerfile that carries `FROM llgenie/base-cpu:<sha>` is passed through the seam
THEN the text written to the build context contains no unqualified `FROM llgenie/base-` line

#### Scenario: the seam-rewritten cell text passes the guard

- **Given** a committed cell Dockerfile whose `FROM` line names the internal base tag
- **When** `_combine_base_stage` merges the base into it and the guard runs on the result
- **Then** the guard returns the text unchanged
- **Test:** `tests/test_engine_image_base_seam.py::test_the_combined_cell_text_carries_no_unpublished_base_ref`

#### Scenario: the raw committed text would be refused

- **Given** the same cell Dockerfile read without the seam
- **When** the guard runs on that raw text
- **Then** it raises `SystemExit` naming the route and the offending line
- **Test:** `tests/test_engine_image_base_seam.py::test_the_guard_refuses_a_cell_text_that_skips_the_seam`

#### Scenario: a published base reference is not a finding

- **Given** a cell text whose `FROM` is `FROM ghcr.io/<org>/llgenie/llgenie/base-cpu:<tag>`
- **When** the guard runs on it
- **Then** it returns the text unchanged
- **Test:** `tests/test_engine_image_base_seam.py::test_a_registry_qualified_base_ref_is_allowed`

#### Scenario: the covered routes are real

- **Given** `CELL_BUILD_ROUTES` in `scripts/engine_image.py`
- **When** each name is looked up in the module
- **Then** every name resolves to a defined function
- **Test:** `tests/test_engine_image_base_seam.py::test_every_named_route_exists_in_the_module`
