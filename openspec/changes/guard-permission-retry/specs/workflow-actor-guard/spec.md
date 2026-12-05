# workflow-actor-guard

## MODIFIED Requirements

### Requirement: the actor guard reads a permission level, not a transport failure

Every workflow that can reach the registry or change the repository MUST gate its actor with the
owner/collaborator guard, and that guard MUST decide from the permission level GitHub answers — never
from the absence of an answer caused by a throttled request. A permission read whose response names a
rate limit MUST be retried within a bound before the guard decides; when the bound is exhausted the
guard MUST refuse and name the throttle as the reason. A 404 (an actor that is not a collaborator at
all, e.g. the repository bot on a foreign head) is a real `none` and is refused without retries
(issue #495, #510, #295).

WHEN the permission read is answered with `API rate limit exceeded for installation`
THEN the guard retries the same read, up to the bound, before deciding.

#### Scenario: a throttled read is retried and the collaborator passes

- **Given** a fake `gh` that answers the first permission read with a rate-limit message and the
  second with `write`
- **When** the real guard script is run with that fake and a write collaborator as the actor
- **Then** the guard exits 0 and its output records the retry
- **Test:** `tests/test_workflow_guards.py::test_a_throttled_permission_read_is_retried_and_the_collaborator_passes`

#### Scenario: a throttle that never clears is refused as a throttle

- **Given** a fake `gh` that answers every permission read with a rate-limit message
- **When** the real guard script is run with that fake
- **Then** the guard exits 1, refuses after the bound, and names the rate limit rather than claiming
  the actor has no write access
- **Test:** `tests/test_workflow_guards.py::test_a_permission_read_throttled_past_the_bound_is_refused_naming_the_throttle`

#### Scenario: a genuine non-collaborator is still refused immediately

- **Given** a fake `gh` that answers the permission read with a 404, as GitHub does for a login that
  is not a collaborator
- **When** the real guard script is run with that fake on a same-repo head
- **Then** exactly one read is made for that actor and the guard exits 1 with `permission: none`
- **Test:** `tests/test_workflow_guards.py::test_a_stranger_is_refused_on_a_single_permission_read`

#### Scenario: one guard body, every site

- **Given** every workflow that carries the guard
- **When** the guard step bodies are compared
- **Then** they are byte-identical, so the retry rule cannot land in one workflow and miss another
  (issue #295)
- **Test:** `tests/test_workflow_guards.py::test_every_guard_step_is_byte_identical`
