# security-handoff-step-presence-3418

## ADDED Requirements

### Requirement: the handoff steps are asserted as executed commands

`scripts/security_scan.py::check()` MUST require a command line for each load-bearing handoff target in `.github/workflows/security-scan.yml`: `make security-scan-images`, `make security-published-reports`, `make security-scan-coverage` and `make security-issues`. The assertion MUST accept both command shapes the workflow uses — an inline `run: make <target>` and a bare `make <target>` line inside a `run: |` block — and MUST NOT be satisfied by a `#` comment, a step's `name:` label, or a mention in an unrelated step. This is the command-line form introduced for the tree-scan/verdict steps by #3347, applied to the handoff half.

WHEN the published-image manifest is non-empty and the daily workflow is checked
THEN deleting any handoff command makes `check()` return non-zero naming that command and its owning issue, while a workflow that still executes all four commands passes.

#### Scenario: deleting the published-image scan step reds the gate

- **Given** a copy of the committed workflow with the `make security-scan-images` step removed and the header comment intact
- **When** `check()` reads that copy
- **Then** it returns 1 and names `make security-scan-images` and #2706
- **Test:** `tests/test_security_scan.py::test_check_sees_deleted_published_handoff_steps`

#### Scenario: deleting the report-fold or coverage step reds the gate

- **Given** a copy with the `make security-published-reports` step removed, and a second copy with the `make security-scan-coverage` step removed
- **When** `check()` reads each copy
- **Then** each returns 1, names the removed step and cites #3157
- **Test:** `tests/test_security_scan.py::test_check_sees_deleted_published_handoff_steps`

#### Scenario: deleting the finding-filing step reds the gate

- **Given** a copy with the `make security-issues` step removed while the header comment still mentions it
- **When** `check()` reads that copy
- **Then** it returns 1, names `make security-issues` and cites #3418
- **Test:** `tests/test_security_scan.py::test_check_sees_deleted_published_handoff_steps`

### Requirement: the assertion is a subset, not a roster

The presence assertion MUST stay a subset check: adding a step or a comment — including one that names the required targets — MUST NOT red the gate. No test MAY assert an exact list or count of workflow steps.

WHEN the workflow gains an unrelated step or comment but still executes every required command
THEN `check()` returns 0.

#### Scenario: an added step and a mention-only comment stay green

- **Given** the committed workflow plus an unrelated `run: echo hi` step and a `#` comment naming `make security-issues`
- **When** `check()` reads it
- **Then** it returns 0
- **Test:** `tests/test_security_scan.py::test_unrelated_step_and_comment_do_not_red_the_handoff_gate`

### Requirement: no gate weakening

The fix MUST NOT add an allowlist entry, widen a severity set, set `require_fix: false`, empty `fail_on`, or add an inline scanner suppression. `data/security-policy.json` MUST remain `fail_on=["critical","high"]`, `pr_fail_on=[]`, `enforce_events=["schedule","workflow_dispatch"]`, `require_fix=true`.

#### Scenario: the shipped policy is untouched by the handoff fix

- **Given** the diff at the fixing head
- **When** the changed paths and the policy are read
- **Then** only the gate script, its tests, this change, the dated note and the changes fragment differ, and the policy values above hold
- **Test:** `tests/test_security_scan.py::test_the_policy_and_digests_are_sane`
