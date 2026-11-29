# issue-bot-trigger

## ADDED Requirements

### Requirement: FORCE_ISSUE is set only by explicit triggers

The issue-bot dispatch step MUST derive `FORCE_ISSUE` from exactly two event shapes: a
`workflow_dispatch` whose `inputs.issue_number` is non-empty, and an `issues` `labeled` event whose added
label is `agent:implement`. A `labeled` event for any other label MUST yield an empty `FORCE_ISSUE`, so
the dispatcher takes its cap/pick path instead of treating an incidental label edit as an owner-forced
implementation. The workflow MUST NOT weaken #3116 (a real forced call at the 3/day cap still fails
loudly), MUST NOT remove the `blocked` guard (#3121), and MUST keep `issue_number` optional (#472).

WHEN a label other than `agent:implement` is added to any issue
THEN the dispatch step passes an empty `FORCE_ISSUE` and the run does not red `main` for a cap refusal.

#### Scenario: an incidental label is not an implement request

- **Given** an `issues` `labeled` event with label `agent:refined`, `blocked`, or any lane label
- **When** the dispatch step's `FORCE_ISSUE` expression is evaluated
- **Then** the value is empty, and `make issue-bot-dispatch` receives no `--force-issue` flag
- **Test:** `tests/test_issue_bot_trigger_scope.py::test_an_incidental_label_does_not_force_dispatch`

#### Scenario: the explicit label and the owner's dispatch still force

- **Given** an `issues` `labeled` event with label `agent:implement`, or a `workflow_dispatch` with
  `inputs.issue_number=1234`
- **When** the `FORCE_ISSUE` expression is evaluated (and the real recipe expanded for `1234`)
- **Then** the value is the issue number, and `make issue-bot-dispatch` receives `--force-issue 1234`
- **Test:** `tests/test_issue_bot_trigger_scope.py::test_the_explicit_label_and_owner_dispatch_still_force`

#### Scenario: the negative control fails on the unscoped expression

- **Given** the pre-fix expression `github.event.issue.number || inputs.issue_number || ''`
- **When** the same event shapes are evaluated against it
- **Then** the incidental-label case yields a non-empty `FORCE_ISSUE`, so the test fails on the pre-fix
  tree and passes on the fixed one
- **Test:** `tests/test_issue_bot_trigger_scope.py::test_the_pre_fix_expression_fails_the_negative_control`
