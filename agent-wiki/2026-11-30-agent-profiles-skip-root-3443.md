# 2026-11-30 — the unlistable-base test now skips under root too

Issue: [#3443](https://github.com/asimov-agent/llgenie/issues/3443). Routed from the #3385 rebase sweep at PR #3378 head `18922717b5b8`.

## What failed

`tests/test_agent_profiles.py::test_an_unlistable_base_skips_and_names_the_directory_it_rejected` asserted the #923 skip contract against a fixture made "unlistable" by `profiles.chmod(0o111)` (`tests/test_agent_profiles.py:1963`). Mode bits do not bind root: the container's root user listed the base, `holds_a_profile()` found `someone/SOUL.md`, and the `SKIPPED` branch never ran. The freshly built fixture files were newer than `_STARTED`, so the SNAPSHOT caveat printed instead:

```
> assert "SKIPPED" in err, err
E AssertionError: [check-agent-profiles] live-profile comparison is a SNAPSHOT: ... someone/SOUL.md ...
1 failed in 0.10s
```

The exact command under `-u root` on a pristine worktree of `origin/main@df9b06c115876fc4733cd587424f582e606bf657` reproduced the red; the same command with the Makefile's uid mapping passed. That is why the failure was attributed to a rebased PR: a root-invoked container saw it, a uid-mapped one did not.

## Decision

Do not make the gate reject a base root can legitimately read. Fix the TEST's premise instead: monkeypatch `Path.iterdir` so the fixture profiles base raises `PermissionError` and everything else delegates to the real method. That enters the existing OSError branch of `holds_a_profile()` (`scripts/check_agent_profiles.py:431-432`) on every host, leaving all four `SKIPPED` assertions meaningful and the gate itself byte-identical.

## Verified

- Pre-fix (negative control), `-u root`: 1 failed, 0 passed, rc=1; `-u <mapped uid>`: 1 passed.
- Post-fix, `-u root`: 1 passed; `-u <mapped uid>`: 1 passed; full `tests/test_agent_profiles.py` under `-u root`: 161 passed, rc=0.
- The four assertions are unchanged; no assertion was deleted or weakened and `snapshot_caveat()` was not touched.

## Status

OpenSpec change `agent-profiles-skip-root-3443`; branch `ci/fix-agent-profiles-snapshot-race`. No merge, no auto-merge arm, no push to `main`; no edit to PR #3378's branch.
