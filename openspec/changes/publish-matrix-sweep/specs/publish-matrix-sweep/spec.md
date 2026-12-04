# publish-matrix-sweep

## MODIFIED Requirements

### Requirement: `--all` sweeps the committed fleet
When `check-engine-pins-published` is run with `ALL=1`, the check MUST verify every
committed enabled engine×variant cell's exact tag — not the engines this change
repins. A scheduled run repins nothing, so routing `--all` to the repin diff makes the
fleet gate vacuously green and no publish gap can ever be swept.

#### Scenario: a scheduled fleet gate runs the committed sweep
- **Given** a head where no engine pin changed
- **When** `check --all` runs
- **Then** the committed sweep runs and the sweep's own report line appears
- **And** the repin-diff "nothing to check" line is not the whole verdict
- **Test:** `tests/test_check_engine_pins_published.py::test_check_all_routes_the_committed_sweep_not_the_repin_diff`

#### Scenario: a plain check keeps its repin scope
- **Given** `check` is invoked without `--all`
- **When** `main()` dispatches
- **Then** the repin diff runs and the committed sweep does not
- **Test:** `tests/test_check_engine_pins_published.py::test_check_all_routes_the_committed_sweep_not_the_repin_diff`

## ADDED Requirements

### Requirement: every resolved published cell reports its publish age
For every cell the committed sweep resolves, the check MUST read the registry version
index for that package, find the version carrying the exact tag, and report the age of
that version against the freshness window. The freshness window MUST equal the publish
artifact retention (`30` days), so the walk bound and the age probe cannot disagree.

#### Scenario: the census names the oldest published cell
- **Given** committed cells whose registry versions carry `created_at` dates
- **When** the age probe runs
- **Then** one line reports how many cells were measured and which is oldest
- **Test:** `tests/test_check_engine_pins_published.py::test_a_fresh_census_still_reports_the_publish_age_of_every_cell`

#### Scenario: a cell inside the window is not named
- **Given** a published cell whose version was created inside the window
- **When** the age probe runs
- **Then** no `[aged]` line and no `AGE-UNKNOWN` line is emitted for it
- **Test:** `tests/test_check_engine_pins_published.py::test_a_cell_inside_the_window_reports_no_age`

#### Scenario: the window is the retention window
- **Given** `engine-build.yml`'s artifact `retention-days`
- **When** the freshness constant is read
- **Then** it equals that value
- **Test:** `tests/test_check_engine_pins_published.py::test_the_freshness_window_is_the_publish_lane_retention_window`

### Requirement: age never reddens a gate, and an unknown age never asserts a rebuild
A published cell older than the window MUST NOT fail the check — only a manifest-unknown
may. A cell whose version index cannot be read MUST report `AGE-UNKNOWN` and MUST NOT be
asserted as needing a rebuild.

#### Scenario: an aged cell stays green and names itself
- **Given** a published cell older than the window
- **When** the age probe runs
- **Then** the check exits 0 and emits `[aged] <engine> <variant> <tag-suffix>`
- **Test:** `tests/test_check_engine_pins_published.py::test_an_aged_published_cell_names_itself_for_a_sweep_and_stays_green`

#### Scenario: an unreadable index is an unknown, not a gap
- **Given** a version index that raises
- **When** the age probe runs
- **Then** the cell is reported `AGE-UNKNOWN` and no rebuild is asserted for it
- **Test:** `tests/test_check_engine_pins_published.py::test_an_unreadable_index_reports_age_unknown_and_never_asserts_a_rebuild`

### Requirement: the age probe is opt-in
The version-index reads MUST happen only when `ENGINE_PINS_AGE` is on. Every other lane
keeps today's registry reads unchanged.

#### Scenario: no knob, no extra reads
- **Given** `ENGINE_PINS_AGE` unset
- **When** the committed sweep runs
- **Then** the version index is never fetched
- **Test:** `tests/test_check_engine_pins_published.py::test_the_age_probe_is_off_until_a_lane_asks_for_it`

### Requirement: registry-liveness sweeps the aged cells, guarded and bounded
`registry-liveness.yml` MUST read the `[aged]` lines before its green exit, and MUST
dispatch a coalesced `push=true` engine-build sweep for them only when the publish
guards allow it and the lane has not swept within `AGE_SWEEP_COOLDOWN_DAYS`.

#### Scenario: the aged lines are read before the green exit
- **Given** a fleet gate that found every cell published
- **When** the dispatch step runs
- **Then** `aged.txt` is parsed before the "nothing to dispatch" exit
- **And** the dispatch goes through the shared `dispatch_sweep()` function
- **Test:** `tests/test_check_engine_pins_published.py::test_registry_liveness_reads_the_aged_lines_before_its_green_exit`

#### Scenario: a sweep fires at most once a week
- **Given** registry-liveness fires three times a day
- **When** the age sweep is considered
- **Then** it is skipped while a `workflow_dispatch` engine-build ran within the cooldown
- **Test:** `tests/test_check_engine_pins_published.py::test_registry_liveness_reads_the_aged_lines_before_its_green_exit`

### Requirement: a registry package ref is read whole
A registry ref `ghcr.io/<owner>/<package>:<tag>` MUST be split so the package is the
full path after the owner (`llgenie/ollama`), percent-encoded for the versions
endpoint. Splitting at the first slash names the host as the owner and 404s every cell.

#### Scenario: a dotted, slashed package resolves to one package
- **Given** the ref `ghcr.io/asimov-agent/llgenie/llama-cpp:779b413a-810aa922-rocm`
- **When** the package is extracted
- **Then** the owner is `asimov-agent` and the package is `llgenie/llama-cpp`
- **Test:** `tests/test_check_engine_pins_published.py::test_the_package_of_a_registry_ref_is_read_whole`
