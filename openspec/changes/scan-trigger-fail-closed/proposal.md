# scan-trigger-fail-closed — proposal

Issue: [#3441](https://github.com/asimov-agent/llgenie/issues/3441)

## Why

`make check-security-scan` is the admission gate that keeps `security-scan.yml` a pipeline of its
own (issue #738). Its trigger loop denies exactly two names (`push`, `pull_request`), so a newly
wired gating event — `pull_request_target`, `pull_request_review`, `merge_group`, `workflow_run`,
`issue_comment` — passes the gate and lets a pre-existing advisory red a pull request. The success
line then lists whatever triggers were read as though they were expected, certifying the defect.
Deny-lists need an update per new event; an allow-list of the two events this pipeline is allowed
to fire on fails closed on every unknown event without another edit.

## What Changes

- **`scripts/security_scan.py`** — replace `NEVER_GATING = ("push", "pull_request")` and its
  "for each forbidden name" loops with the admitted set `{schedule, workflow_dispatch}`. The gate
  refuses a workflow whose trigger set is not a subset of that set (naming each extra event and
  issue #738), refuses a policy whose `enforce_events` contains any other event, and stops naming
  the workflow's read triggers in the `OK` line as expected. Behaviour-level subset check: adding
  an unrelated trigger or step does not change the verdict; only a non-admitted event reds it.
- **`tests/test_security_scan.py`** — negative controls built from the real workflow with one
  extra event injected for each of `pull_request_target`, `pull_request_review`, `merge_group`,
  `workflow_run` and `issue_comment`: each must return non-zero and name the event and #738; the
  unmodified workflow must stay green. The assertion is on behaviour, not an exact roster string.
- Documentation note and `docs/changes.d` fragment indexed in the same change, as `AGENTS.md`
  requires for a script/test change.

## Not covered

- The four enforcement steps the handoff gate certifies are tracked separately in #3418; this
  change does not alter them.
- Scan policy severity data (`data/security-policy.json`) is unchanged: #738 keeps severity policy
  as data, and no permit (`require_fix: false`, emptied `fail_on`, allowlist entry, inline
  `# nosemgrep:`) is introduced here.
- The host-bot capability pin is #1038 and the PR-gate seams are #1010; neither is in this scope.
