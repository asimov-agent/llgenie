# Spec Delta: agent-image-landing-gate

## ADDED Requirements

### Requirement: The landing record reads the agent-image lane back

`scripts/post_merge_live_check.py` SHALL read `publish-agent-image.yml` as a conditional lane:
the wiring set it checks is derived from `scripts/ci_images.py` (`IMAGES["agent"]` and the test-image
inputs the agent is built FROM), never from the YAML, and the verdict is required only when a
landing on `main` touched that set. The lane verdict SHALL be printed as its own line with the run
id, the wiring landing sha and the state, and SHALL never print a payload or a token.

#### Scenario: a landing that touched the wiring must have a publish run

- **Given** a newest `main` commit `W` that changed `containers/agent/Dockerfile`
- **When** `lane_verdict` is run with no `publish-agent-image.yml` run on main
- **Then** the verdict is `red` and names `W` and the dispatch remedy (issue #2935)
- **Test:** `tests/test_post_merge_live_check.py::test_a_wiring_landing_with_no_publish_run_is_red`

#### Scenario: the publish run must measure the wiring landing

- **Given** wiring landing `W` and a publish run concluded `success` at head `H` where `W` is an
  ancestor of `H`
- **When** `lane_verdict` is run
- **Then** the verdict is `green` and carries the run id
- **Test:** `tests/test_post_merge_live_check.py::test_the_lane_is_green_when_the_publish_run_covers_the_wiring_landing`

#### Scenario: wiring that landed after the last publish run is drift

- **Given** wiring landing `W` and a publish run concluded `success` at a head that is not a
  descendant of `W`
- **When** `lane_verdict` is run
- **Then** the verdict is `red` naming both shas
- **Test:** `tests/test_post_merge_live_check.py::test_wiring_that_landed_after_the_publish_run_is_red`

#### Scenario: a failed publish run is a verdict, not a pending read

- **Given** wiring landing `W` and a publish run at `W` concluded `failure`
- **When** `lane_verdict` is run
- **Then** the verdict is `red` with conclusion `failure`
- **Test:** `tests/test_post_merge_live_check.py::test_a_failed_publish_run_is_red_not_pending`

#### Scenario: an in-flight lane is pending, never red

- **Given** wiring landing `W` and a publish run at `W` with status `in_progress`
- **When** `lane_verdict` is run
- **Then** the verdict is `pending` and `main` exits 3, not 1
- **Test:** `tests/test_post_merge_live_check.py::test_an_in_flight_publish_lane_is_pending_not_red`

#### Scenario: a landing that touched no wiring needs no publish run

- **Given** the newest `main` landing that touched the wiring is `W`, and the newest publish run
  concluded `success` at a descendant of `W`
- **When** `lane_verdict` is run
- **Then** the verdict is `green`, and a lane with no runs at all is `red` only because the wiring
  landing exists
- **Test:** `tests/test_post_merge_live_check.py::test_the_lane_is_conditional_on_the_wiring_landing`

### Requirement: The workflow filter and the wiring set are one set

The `paths` filter of `publish-agent-image.yml` SHALL cover exactly the paths
`post_merge_live_check.wiring_paths()` derives, so a merge that moves the agent tag cannot fall
outside the lane's own trigger.

#### Scenario: every tag input is in the trigger filter

- **Given** `ci_images.inputs("agent")` and `ci_images.inputs("test")` for this tree
- **When** each is matched against the workflow's `paths` entries
- **Then** every one is covered
- **Test:** `tests/test_post_merge_live_check.py::test_the_gate_reads_the_same_wiring_set_the_publish_filter_filters_on`
