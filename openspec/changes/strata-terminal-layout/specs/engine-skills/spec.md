# Engine skills address the layout their pin actually has

## ADDED Requirements

### Requirement: an engine skill's install and launch steps name the paths of the pinned upstream

`skills/engines/<engine>/SKILL.md` is the only source of the generated image:
`make generate-engine-params` renders `containers/engines/params/<engine>.json` and the per-arch
Dockerfiles from it. When the upstream moves a file, the skill must move with it, or the image
build fails on a path that does not exist (issue #3543).

#### Scenario: strata installs its python from terminal/requirements.txt

- **GIVEN** the strata skill at the pin `v0.2.23` / `3cc9d598dcf98b7e7efd3cc706d818c97fceb292`, where the repository root has no `requirements.txt`
- **WHEN** the install steps are rendered
- **THEN** the venv is created at `{src}/terminal/py` and fed by `{src}/terminal/requirements.txt`
- **AND** no step reads `{src}/requirements.txt` or `{src}/py`
- **Test:** `tests/test_engine_skills.py::test_strata_build_and_launch_read_the_terminal_layout`

#### Scenario: strata builds and serves from terminal/, with the binary in terminal/engine/strata

- **GIVEN** the strata skill's binary, pre_launch and launch lines
- **WHEN** the skill is read
- **THEN** `binary` is `{src}/terminal/engine/strata`
- **AND** both launch lines begin with `cd {src}/terminal` and the server is `serve/server.py`
- **Test:** `tests/test_engine_skills.py::test_strata_build_and_launch_read_the_terminal_layout`

#### Scenario: the AMD architecture reaches CMake through the flag the pin reads

- **GIVEN** the strata skill and an RDNA3 card (`gpu_targets=gfx1100`)
- **WHEN** the rocm build plan is rendered
- **THEN** the configure command contains `-DCMAKE_HIP_ARCHITECTURES=`
- **AND** it contains no `-DGPU_TARGETS=` cmake flag, which `engine/cmake/hip_backend.cmake` never reads
- **Test:** `tests/test_engine_skills.py::test_strata_rocm_build_passes_hip_architectures_not_gpu_targets`

#### Scenario: an engine whose backend rejects an arch overrides the shared fat list

- **GIVEN** the shared `FAT_GPU_TARGETS` list, which contains `gfx942`, and Strata's HIP CMake, which `FATAL_ERROR`s on any gfx outside its validated sets
- **WHEN** the strata rocm container spec is read
- **THEN** `gpu_targets` is `gfx1030;gfx1100;gfx1101;gfx1200;gfx1201` and contains no `gfx942`
- **AND** the variant's arch list is that override, not the fat fallback
- **Test:** `tests/test_engine_skills.py::test_strata_rocm_image_drops_the_arch_its_hip_cmake_fatals_on`

### Requirement: a pin is only valid while its binary answers the flags the image documents

`make check-engine-skill-flags` (#580, #625) refuses a documented flag that does not answer:
"EVERY documented flag must answer on its own — one working flag never vouches for a dead one",
and the help family (`-h`, `--help`) must be answered. When an upstream release makes a documented
flag crash, the newest release that answers is the pin — the gate is not exempted for the engine
(issue #5944).

#### Scenario: strata's pin stays below the release whose `--help` dumps core

- **GIVEN** upstream Niko1221/Strata#7754, in which the engine binary segfaults on `--help` from v0.2.24 (measured in the built image: exit 139 after 18,219 bytes; rocm answers neither `-h` nor `--help`)
- **WHEN** the strata skill's pin is read
- **THEN** the version is a release before v0.2.24
- **AND** the skill names issue #5944 as the reason for the hold
- **Test:** `tests/test_engine_skills.py::test_strata_pin_is_held_below_the_release_whose_help_crashes`

### Requirement: the vendored strata map proves itself from the vendor alone

`make sync-strata-models` vendors the pinned setup.py and the import surface it needs
(`make check-strata-models`, #519). A probe that satisfies an import from the live checkout
proves nothing: the vendor must be able to import on its own, including a sibling that the pinned
setup.py puts on `sys.path` from its own `tools/` directory.

#### Scenario: a sibling that lives in tools/ is copied into the vendor

- **GIVEN** a pinned setup.py that inserts its own `tools/` on `sys.path` and imports `download_source` from there
- **WHEN** `sync` vendors the tree it was given
- **THEN** `download_source.py` is written into the vendor and recorded in the manifest with its sha256
- **AND** the hermetic `check` re-derives the same map from the vendor directory alone
- **Test:** `tests/test_strata_terminal_setup.py::test_a_sibling_in_tools_is_vendored_not_borrowed_from_the_checkout`

#### Scenario: the vendor probe cannot import from the checkout

- **GIVEN** the vendor probe runs inside the same process as the checkout read
- **WHEN** the probe is attempted
- **THEN** every `sys.path` entry under the resolved source roots is removed and every module whose file lives there is purged, so a module found in the checkout never counts as vendored
- **Test:** `tests/test_strata_terminal_setup.py::test_a_sibling_in_tools_is_vendored_not_borrowed_from_the_checkout`
