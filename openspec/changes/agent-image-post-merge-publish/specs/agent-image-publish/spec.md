# Spec Delta: agent-image-post-merge-publish

## ADDED Requirements

### Requirement: A merge that changes the agent wiring publishes the agent image

`publish-agent-image.yml` SHALL declare a `push` trigger on `main` whose `paths` filter covers
exactly the inputs `scripts/ci_images.py` hashes into `tag("agent")`: the agent Dockerfile, every
script the build runs, the `agents/` lane tree, the `.hermes/skills` tree, and the test-image inputs
the agent image is built FROM. The lane SHALL still declare `workflow_dispatch` as the human
override.

#### Scenario: an agent-wiring merge triggers the lane

- **Given** `.github/workflows/publish-agent-image.yml` at its committed state
- **When** the trigger block is parsed
- **Then** it declares `push` on `branches: ["main"]` with a non-empty `paths` filter
- **Test:** `tests/test_ci_images.py::test_agent_publish_triggers_on_a_merge_to_main`

#### Scenario: the filter is the tag's own inputs, not a blanket glob

- **Given** every file `ci_images.inputs("agent")` returns for this tree
- **When** each is matched against the workflow's `paths` entries
- **Then** every one of them is covered, and the filter contains no `**` catch-all
- **Test:** `tests/test_ci_images.py::test_agent_publish_paths_are_the_agent_tag_inputs`

#### Scenario: an unrelated merge is outside the filter

- **Given** the trigger's `paths` filter
- **When** a merge touches only `README.md` and `scripts/audit_acceptance_ticks.py`
- **Then** neither path matches, so the lane is not triggered
- **Test:** `tests/test_ci_images.py::test_an_unrelated_merge_is_outside_the_agent_publish_filter`

### Requirement: The privilege model survives the new trigger

The lane's `guard` job SHALL run before any secret is read and SHALL refuse an actor that is not
the owner or a collaborator with `write`/`maintain`/`admin`, for every trigger event; the publish
step SHALL still run `make agent-image-push-check` before the build, and
`make agent-image-source-check` SHALL still read the `llgenie.agent.source` label back off the
resolved image so a publish that did not happen stays a named failure.

#### Scenario: the guard is the first job and reads the actor of the event

- **Given** the workflow's job list
- **When** the guard step's env is inspected
- **Then** it passes `github.actor` and `github.triggering_actor` and refuses a non-collaborator
- **Test:** `tests/test_ci_images.py::test_agent_publish_guard_precedes_the_publish_and_reads_the_actor`

#### Scenario: a stale published image is still named

- **Given** a registry whose resolved `:latest` carries a source label older than the tree hash
- **When** `ci_images.py source-check agent` runs
- **Then** it exits non-zero naming both hashes
- **Test:** `tests/test_ci_images.py::test_source_check_still_reds_a_stale_published_stamp`

## MODIFIED Requirements

### Requirement: The CI-discipline roster states the lane's live trigger

`scripts/check_ci_discipline.py`'s `AGENT_LANES` rationale for `publish-agent-image.yml` SHALL
describe the lane as dispatch **plus** a path-filtered push to `main` (issue #5915), and the
workflow header SHALL state the same trigger surface.

#### Scenario: the roster does not lie about the trigger

- **Given** `AGENT_LANES["publish-agent-image.yml"]` and the workflow header
- **When** `make check-ci-discipline` runs
- **Then** both name the merge trigger, and the gate exits 0
- **Test:** `tests/test_ci_images.py::test_agent_publish_lane_is_registered_with_its_live_trigger`
