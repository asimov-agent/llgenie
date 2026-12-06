# Spec Delta: fleet-base-engine-bump

## ADDED Requirements

### Requirement: The fleet's upstream base refs are digest-pinned, and dead pins are dropped

`scripts/engine_skills.py` names one upstream base ref per backend, and `containers/base-pins.json`
SHALL pin the digest of exactly the refs the renderers name. Bumping a ref is a one-line change
that moves the content-addressed base tag — and therefore every engine tag built on it — so
`make refresh-base-pins` must resolve the new ref's digest, and `make check-base-pins` must fail
on any ref that is not pinned. A pin left for a ref no Dockerfile builds on is a finding.

#### Scenario: every base ref the renderers name is pinned

- **Given** the refs `DEFAULT_BASE` and `RUNTIME_BASE` name for each backend
- **When** the committed `containers/base-pins.json` is read
- **Then** every one of those refs carries a `sha256:` digest
- **Test:** `tests/test_base_pins.py::test_every_base_ref_the_renderers_name_is_pinned_in_the_committed_file`

#### Scenario: an unpinned base ref is a finding

- **Given** a base Dockerfile that renders `FROM <ref>` with no entry for `<ref>` in the pin file
- **When** `make check-base-pins` runs
- **Then** it exits non-zero and names the ref and the remedy
- **Test:** `tests/test_base_pins.py::test_check_names_the_base_ref_that_is_not_pinned`

#### Scenario: a superseded base pin is dropped on refresh

- **Given** a pin file that still names `nvidia/cuda:13.0.2-devel-ubuntu24.04` while the renderers
  name the newer tag
- **When** `make refresh-base-pins` runs
- **Then** the dead ref is removed and only the live refs remain
- **Test:** `tests/test_base_pins.py::test_refresh_drops_a_pin_for_a_base_the_fleet_no_longer_builds`

### Requirement: Every engine stage refreshes the distro snapshot it inherits

`render_dockerfile` SHALL emit a distro-refresh layer (`apt-get update && apt-get upgrade -y`)
in every stage that starts from an image other than the fleet's own toolchain base, before that
stage's install layer. `apt-get install` never upgrades a package the base image already shipped,
so without the layer a rebuild re-ships the same frozen distro packages and the advisories never
clear.

#### Scenario: a generated Dockerfile refreshes before it installs

- **Given** every committed engine Dockerfile in `containers/engines/dockerfiles/`
- **When** `make check-engine-distro-refresh` walks its stages
- **Then** no apt stage on an inherited base installs without upgrading first
- **Test:** `tests/test_engine_distro_refresh.py::test_every_generated_dockerfile_refreshes_the_distro`

#### Scenario: the render emits the refresh ahead of the install

- **Given** a cell whose Dockerfile starts from an external base (`vllm/cuda`)
- **When** `render_dockerfile` produces its text
- **Then** the `apt-get upgrade` layer precedes the `apt-get install` layer
- **Test:** `tests/test_engine_distro_refresh.py::test_rendering_a_cell_emits_the_refresh_before_its_install`

#### Scenario: the refresh moves the published tag

- **Given** a cell's committed Dockerfile, hashed as an identity input
- **When** the same bytes are hashed without the distro-refresh layer
- **Then** `_image_inputs` differs, so the published tag for that cell changes
- **Test:** `tests/test_engine_distro_refresh.py::test_the_refresh_layer_moves_the_published_tag`

#### Scenario: the gate reds a Dockerfile without the refresh

- **Given** a Dockerfile text whose apt layer installs without upgrading
- **When** the gate reads it
- **Then** it returns a finding naming the file, and the same text with the upgrade layer returns
  none
- **Test:** `tests/test_engine_distro_refresh.py::test_the_gate_reds_a_dockerfile_without_the_refresh`

#### Scenario: a stage built on the fleet's own base is exempt

- **Given** a stage whose `FROM` is `llgenie/base-<backend>`, which already upgrades its distro
- **When** the gate reads it
- **Then** it is not a finding
- **Test:** `tests/test_engine_distro_refresh.py::test_a_stage_built_on_our_own_base_is_exempt`

### Requirement: An engine pin holds when the newest release cannot answer its flags

`make engine-bump-daily` may move an engine to the newest upstream release only when that release
answers the engine's documented flags. Where a newer release segfaults, the skill carries the
newest usable pin and states the reason.

#### Scenario: strata stays below the release whose help crashes

- **Given** Strata releases from `v0.2.24` SIGSEGV on `--help`/`-h` (issue #5944)
- **When** the strata skill's pin and its params are read
- **Then** the pin predates that release, the params carry the same pin, and the skill names the
  reason
- **Test:** `tests/test_engine_pins_hold.py::test_strata_is_held_below_the_release_whose_help_crashes`

### Requirement: Superseded registry tags are pruned by an explicit seam

`scripts/registry_tag_gc.py` SHALL list, per published package, the GHCR versions whose tags are
named by no committed manifest **and whose cell already has a published replacement**, and delete
them only when `GC=1` is passed. A cell is an engine pin plus variant, ignoring the content hash:
while the tag a manifest names has not been built, the previous tag of that cell is kept, so a
sweep run from a branch whose pins moved can never empty an image a landed manifest still pins
(issue #6166), and the report names every such deferral. The sweep defaults to
the namespace the committed manifests name — the one every launcher, roster and scan reads — and
adds the token's own namespace only when `ALL=1` is passed; every DELETE is scoped to the namespace
the version came from. The seam reports what it
removed, never runs in a workflow, and never touches a tag the committed matrix names.

#### Scenario: a tag no manifest names is reported as superseded

- **Given** a package whose committed tag is published, plus a version tagged only with an older content hash of the same cell
- **When** the GC builds its candidate list
- **Then** that older version is a candidate, and nothing is deleted without `GC=1`
- **Test:** `tests/test_registry_tag_gc.py::test_a_tag_outside_the_committed_matrix_is_superseded`

#### Scenario: a dead tag is kept while its replacement has not been built

- **Given** a branch whose committed params name a tag the registry has not published yet
- **When** the candidate rule runs against the registry as it stands, with `GC=1`
- **Then** the previous tag of that cell is not a candidate, no DELETE is issued, and the report names the deferral
- **Test:** `tests/test_registry_tag_gc.py::test_a_dead_tag_is_kept_while_its_replacement_has_not_been_built`
- **Test:** `tests/test_registry_tag_gc.py::test_the_buildcache_tag_of_a_live_cell_is_not_pruned_on_its_own`

#### Scenario: a current tag is never a candidate

- **Given** the tag the committed params derive for every matrix cell
- **When** the candidate rule is applied
- **Then** no current tag is a candidate
- **Test:** `tests/test_registry_tag_gc.py::test_the_current_tag_of_a_cell_is_never_a_candidate`

#### Scenario: the wiring `:latest` alias is never pruned

- **Given** a registry version whose only tag is `latest`, and the `llgenie/agent:latest` ref the security lane scans
- **When** the candidate rule is applied
- **Then** neither is reported as superseded
- **Test:** `tests/test_registry_tag_gc.py::test_the_latest_alias_is_never_a_candidate`
- **Test:** `tests/test_registry_tag_gc.py::test_the_scanned_agent_image_is_in_the_keep_set`

#### Scenario: the sweep defaults to the namespace the fleet publishes into

- **Given** a token whose login is the fork while the fleet publishes under the upstream owner
- **When** the namespaces to sweep are resolved with no flag
- **Then** only the namespace the manifests name is swept
- **And** passing `ALL=1` adds the token's own namespace to it, deduped
- **Test:** `tests/test_registry_tag_gc.py::test_the_sweep_names_the_namespace_the_fleet_publishes_into`

#### Scenario: a deletion is addressed to the namespace it came from

- **Given** a superseded version living in the upstream namespace
- **When** the sweep deletes it
- **Then** the DELETE call names `users/<namespace>/packages/container/<package>/versions/<id>` and the report prints the namespace it removed from
- **Test:** `tests/test_registry_tag_gc.py::test_a_deletion_addresses_the_namespace_it_came_from`

#### Scenario: the keep set covers every cell the matrix builds

- **Given** the cells `make engine-image-matrix` emits
- **When** the keep set is built from the committed manifests
- **Then** each cell's tag is in it
- **Test:** `tests/test_registry_tag_gc.py::test_the_keep_set_covers_every_cell_the_matrix_builds`

#### Scenario: a package no manifest names is refused

- **Given** a registry package the repository never references
- **When** the report runs against it with the delete flag
- **Then** it prints a refusal and deletes nothing
- **Test:** `tests/test_registry_tag_gc.py::test_a_package_no_manifest_names_is_refused`
