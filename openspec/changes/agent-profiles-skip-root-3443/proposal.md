# agent-profiles-skip-root-3443 — proposal

Issue: [#3443](https://github.com/asimov-agent/llgenie/issues/3443), routed from the #3385 rebase sweep at PR #3378 head `18922717b5b8`.

## Why

`tests/test_agent_profiles.py::test_an_unlistable_base_skips_and_names_the_directory_it_rejected` is the test for the #923 contract: a live-profile base whose answer cannot be obtained must take the `SKIPPED` path and name the rejected directory. Its fixture made the base "unlistable" with `profiles.chmod(0o111)` at `tests/test_agent_profiles.py:1963`.

That is only unlistable to a non-root process. The container's root user bypasses DAC and lists the directory regardless of mode bits, so `scripts/check_agent_profiles.py:420 holds_a_profile()` read `someone/SOUL.md`, returned True, and the audible `SKIPPED` branch in `main()` (`:1527`) never ran. The freshly created fixture files were newer than `_STARTED`, so `:1578` printed a `SNAPSHOT` caveat where the test expected `SKIPPED`. Measured at clean `origin/main@df9b06c115876fc4733cd587424f582e606bf657`:

```
docker run --rm -u root ... llgenie/test:latest python -m pytest \
  tests/test_agent_profiles.py::test_an_unlistable_base_skips_and_names_the_directory_it_rejected \
  -p no:cacheprovider -q
> assert "SKIPPED" in err, err
E AssertionError: [check-agent-profiles] live-profile comparison is a SNAPSHOT: ... someone/SOUL.md ...
1 failed in 0.10s
```

The same command with the Makefile's uid mapping (`TEST_OPTS`, `-u "$(id -u):$(id -g)"`) passed. A contract test whose verdict depends on which uid invoked pytest asserts nothing on a root host, and its red was misattributed to the rebased PR.

## What Changes

- Force the probe's own `OSError` in the test: monkeypatch `Path.iterdir` so only the fixture's profiles base raises `PermissionError`, delegating every other path to the real method. This enters the genuine `holds_a_profile()` OSError branch (`scripts/check_agent_profiles.py:431-432`) on root and non-root alike.
- Keep the existing four assertions (`SKIPPED`, the rejected directory, `$HERMES_PROFILES_HOME`, `tree checks only, LIVE RULEBOOKS NOT COMPARED`) unchanged — they now measure the skip path on every host.
- Leave the gate itself untouched: no change to `holds_a_profile()`, `main()`, `snapshot_caveat()`, `make check-agent-profiles`, or PR #3378's branch.

## Benefit

One test result regardless of container uid. The #923 skip contract is asserted instead of silently bypassed, and a shared red stops reddening every rebased PR head.

## Not covered

- The SNAPSHOT caveat's behaviour when a live file genuinely changes mid-check is unchanged and remains covered by its own tests in the same file.
- The fix does not make a mode-111 directory unlistable to root; that is correct OS behaviour, not a defect.

## Technical

`tests/test_agent_profiles.py:1953-1992` (fixture OSError seam). Negative control: the pre-fix test at `df9b06c1` reds with the root container command above; the fixed test greens (1 passed under root and under the mapped uid, full file 161 passed under root). Dated note and `docs/changes.d/` row accompany this change; PR body and commit carry the ticked acceptance mirror.
