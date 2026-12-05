# Spec delta: agent-image-publishing

## ADDED Requirements

### Requirement: the agent-image lane fires on every landing onto main

`.github/workflows/publish-agent-image.yml` MUST carry a `workflow_run` trigger on the main
pipeline whose run has completed, so that a landing onto `main` always exercises the lane. The
lane MUST NOT carry a schedule.

#### Scenario: a landing fires the lane

- **Given** the publish lane's `on:` block
- **When** the `workflow_run` trigger is read
- **Then** it names the main pipeline, filters to `main`, and lists `completed` as the type

- **Test:** `tests/test_ci_images.py::test_agent_publish_fires_on_every_landing_of_the_main_pipeline`

#### Scenario: nothing clocks the lane

- **Given** the same `on:` block
- **When** its keys are enumerated
- **Then** `schedule` is absent, and `workflow_dispatch` is still present as the override

- **Test:** `tests/test_ci_images.py::test_agent_publish_is_clocked_by_nothing_and_keeps_the_dispatch_override`

### Requirement: the firing surface the header states is the firing surface the trigger carries

The lane's header comment MUST describe every trigger the `on:` block carries; a header that
claims a surface the trigger does not have is a drift the tests refuse.

#### Scenario: the header names the landing firing

- **Given** the workflow text above `jobs:`
- **When** the trigger-surface comment is read
- **Then** it names the landing firing as well as the path-filtered push and the dispatch override

- **Test:** `tests/test_ci_images.py::test_the_header_names_every_trigger_the_lane_carries`

### Requirement: a firing whose hash is already published defers without a build

When the lane fires and `tag("agent")` is already on GHCR, `scripts/ci_images.py publish agent`
MUST run no `buildx build`, exit 0, and still move `:latest` onto that hash.

#### Scenario: the wiring did not change

- **Given** a registry that already carries the agent's content-hash tag
- **When** `publish agent` runs
- **Then** no build is issued, the exit code is 0, and the output says the tag is already published

- **Test:** `tests/test_ci_images.py::test_a_landing_firing_defers_when_the_agent_hash_is_already_published`

### Requirement: the guard still precedes a landing-fired publish

The `guard` job MUST be a `needs` of the `publish` job for every trigger, including a
`workflow_run` firing, and the guard MUST decide from the actor's collaborator permission before
any secret is read.

#### Scenario: the firing order is guard then publish

- **Given** the lane's jobs
- **When** the publish job's dependencies are read
- **Then** the guard is a requirement of the publish job

- **Test:** `tests/test_ci_images.py::test_the_guard_still_precedes_a_landing_fired_publish`
