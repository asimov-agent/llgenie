# Spec Delta: engine-build-push-group-per-engine

## ADDED Requirements

### Requirement: A publishing engine build serialises with its own engine, not with the fleet

`engine-build.yml`'s `concurrency.group` SHALL key a `push=true` run on the engine it publishes, so
that two runs of the same engine share a group and two runs of different engines do not. The tag a run
writes is `<pin8>-<hash8>-<variant>` inside the package `llgenie/<engine>`: runs of different engines
cannot overwrite each other's image, and a group that serialises them is a queue with no race to
prevent. `queue: max` and `cancel-in-progress: false` MUST stay, so dispatches of one engine still
queue FIFO instead of cancelling each other (#2294).

#### Scenario: two engines publishing at once are in different groups

- **Given** `engine-build.yml`'s concurrency group expression
- **When** it is evaluated for `push=true` with `engine=llama.cpp, arch=cpu` and for `push=true` with `engine=ollama, arch=cpu`
- **Then** the two computed groups are different
- **Test:** `tests/test_ci_concurrency.py::test_engine_build_serialises_publishing_runs_per_engine_but_not_a_narrow_dispatch`

#### Scenario: two variants of one engine still share a group

- **Given** the same concurrency group expression
- **When** it is evaluated for `push=true` with `engine=llama.cpp, arch=cpu` and for `push=true` with `engine=llama.cpp, arch=rocm`
- **Then** the two computed groups are identical, so one engine publishes one build at a time
- **Test:** `tests/test_ci_concurrency.py::test_engine_build_serialises_publishing_runs_per_engine_but_not_a_narrow_dispatch`

#### Scenario: a build-only dispatch is still keyed by engine and arch

- **Given** the same concurrency group expression
- **When** it is evaluated for `push=false` on `llama.cpp/cpu` and on `llama.cpp/rocm`
- **Then** the groups differ, so a narrow dispatch never queues behind a sweep with zero jobs (#621)
- **Test:** `tests/test_ci_concurrency.py::test_engine_build_serialises_publishing_runs_per_engine_but_not_a_narrow_dispatch`

#### Scenario: the push group still queues instead of cancelling

- **Given** `engine-build.yml`'s parsed concurrency block
- **When** its `queue` and `cancel-in-progress` are read
- **Then** `queue == "max"` and `cancel-in-progress` is false (#2294)
- **Test:** `tests/test_ci_concurrency.py::test_engine_build_pending_push_queue_runs_fifo`
