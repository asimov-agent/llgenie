# security-scan-admission

## ADDED Requirements

### Requirement: the scan's trigger set is admitted by subset, never by deny-list

`make check-security-scan` MUST read the `on:` block of `.github/workflows/security-scan.yml` and
refuse the run when any fired event is outside the admitted set `{schedule, workflow_dispatch}`.
Every extra event MUST be named in the failure together with issue #738. A workflow that fires
only admitted events MUST pass this check; a scan must never gate a pull request or a push to
`main` (issue #738), and no other event — including `pull_request_target`,
`pull_request_review`, `merge_group`, `workflow_run` or `issue_comment` — may fire this pipeline.

WHEN a workflow copy with one non-admitted trigger is checked
THEN the gate exits non-zero and names that trigger and issue #738
AND WHEN the unmodified workflow is checked
THEN the gate exits zero without certifying any rejected trigger as expected.

#### Scenario: a new gating event is refused by name

- **Given** the real scan workflow with one extra `pull_request_target:` trigger injected into its `on:` block
- **When** `scripts/security_scan.py check()` reads that copy
- **Then** it returns 1, names `pull_request_target` and cites issue #738
- **And** an otherwise identical copy with no extra trigger returns 0
- **Test:** `tests/test_security_scan.py::test_a_new_gating_trigger_is_refused_fail_closed`

#### Scenario: every new gating event is refused, not just the old two names

- **Given** five copies of the real workflow, each with one of `pull_request_target`, `pull_request_review`, `merge_group`, `workflow_run`, `issue_comment` injected
- **When** the gate checks each copy
- **Then** each returns non-zero and names its injected event and issue #738
- **Test:** `tests/test_security_scan.py::test_a_new_gating_trigger_is_refused_fail_closed`

#### Scenario: the admitted baseline stays green without certifying rejected triggers

- **Given** the unmodified real workflow as a scratch copy
- **When** the gate checks it
- **Then** it returns 0 and the triggers it read are a subset of the admitted set
- **And** the success line no longer names the read triggers as expected
- **Test:** `tests/test_security_scan.py::test_the_real_workflow_stays_inside_the_admitted_trigger_set`

### Requirement: policy enforcement events are admitted by the same set

A policy that names a non-admitted event in `enforce_events` MUST be refused by the same gate,
naming the event and issue #738. The scan policy itself (`data/security-policy.json`) stays
unchanged with `enforce_events = ["schedule", "workflow_dispatch"]`; the gate is a floor against a
future policy edit, not a reason to add an allowlist entry or widen severity data.

WHEN `enforce_events` contains any event outside the admitted set
THEN `make check-security-scan` fails and names that event.

#### Scenario: a known enforcement event outside the admitted set reds the gate

- **Given** a policy with `enforce_events = ["schedule", "issues"]` (`issues` is a known event, but not one of the two admitted events)
- **When** the gate reads it
- **Then** it returns 1 and names `issues` and issue #738
- **Test:** `tests/test_security_scan.py::test_check_refuses_an_empty_or_unknown_enforce_events`
