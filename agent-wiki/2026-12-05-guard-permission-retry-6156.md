# 2026-12-05: the guard retries a throttled permission read (#6156)

## What was verified against the spec

`openspec/changes/guard-permission-retry` requires the actor guard to decide from a permission level,
never from a transport failure. The measurement behind it: PR #6152's guard legs on 2026-12-05 —
check-runs **145803028335** and **145803027990** at head `eedbedb45d92` printed

```
Refused: andyholst is not the owner or a collaborator with write access
(permission: {"message": "API rate limit exceeded for installation. …", "status": "403"} none)
```

while the `engine-build-pr-trigger` guard in the same wave, seconds earlier, answered
`Allowed: same-repo head asimov-agent/llgenie`. The single line
`perm=$(gh api … --jq .permission 2>/dev/null || echo none)` conflated "GitHub could not answer" with
"not a collaborator".

## Key decisions

- The guard body is **one byte-identical block in 35 workflows** (issue #295), so the retry landed in
  all 35 sites in one edit and `test_every_guard_step_is_byte_identical` still pins it.
- Only a response naming a rate limit is retryable. A 404 — the repository bot, a stranger — is a real
  `none` and is refused on the first read, so the guard never burns attempts on a genuine refusal
  (`test_a_stranger_is_refused_on_a_single_permission_read`).
- The bound is three attempts (`for attempt in 1 2 3`) with a pause defaulting to 5 s, doubling per
  attempt, overridable with `GUARD_RETRY_DELAY` so the suite measures the rule without sleeping.
- When the bound is exhausted the guard refuses **as a throttle** ("could not be verified - every
  permission read was rate limited (3 attempts)") rather than claiming the actor lacks write access:
  a false permission claim is a worse failure than an honest infrastructure one.
- The accepted-level case arm stays `admin|maintain|write` only. `read|triage` collaborators are still
  refused on the spot, and the test that reads the accept arm structurally
  (`test_the_write_level_rule_reads_the_decision_not_the_prose`) is untouched.

## Current status

19 tests in `tests/test_workflow_guards.py` pass, including the three new ones
(`test_a_throttled_permission_read_is_retried_and_the_collaborator_passes`,
`test_a_permission_read_throttled_past_the_bound_is_refused_naming_the_throttle`,
`test_a_stranger_is_refused_on_a_single_permission_read`). Implemented on branch
`feat/guard-permission-retry`; the CI re-measurement of the throttle itself belongs to the lane that
files it, not to this change. Issue #6156, PR pending.
