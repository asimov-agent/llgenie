## Why

Every one of the 35 actor guards decides with `gh api "repos/$REPO/collaborators/$u/permission" --jq .permission 2>/dev/null || echo none`. When the Actions installation token is momentarily throttled the call fails, the fallback answers `none`, and the guard refuses a legitimate write collaborator. Measured 2026-12-05 on PR #6152 (head `eedbedb45d92f17159ecf3a4fa4ebe449460276d`): guard check-runs 145803028335 and 145803027990 printed `Refused: andyholst is not the owner or a collaborator with write access (permission: {"message": "API rate limit exceeded for installation. …", "status": "403"} none)` while the trigger leg's guard in the same wave answered `Allowed: same-repo head asimov-agent/llgenie` (issue #6156).

## What Changes

- The permission read is retried a bounded number of times when the answer names a rate limit, with a doubling pause.
- A throttle exhausted the bound is reported as a throttle, not as a permission level.
- Everything else — a 404 (the bot login, #495), a `read`/`triage` collaborator, an unknown actor — still refuses, unchanged.

## Impact

Affected specs: `workflow-actor-guard` (MODIFIED requirement on how the guard reads the permission).
Affected code: the guard step in all 35 `.github/workflows/*.yml` files (one byte-identical body, enforced by `tests/test_workflow_guards.py::test_every_guard_step_is_byte_identical`), plus two new tests in that file.
