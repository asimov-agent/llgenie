# Proposal: secret-history-scan-scoped

## Why

`make secret-scan-history` invokes `gitleaks git /repo` with no log scope, so gitleaks walks
every ref present in the checkout. On the main push run #46728758690 (head `51c0b2e8a`,
2026-12-01T20:05Z) it scanned 1554 commits — 140 more than main's landing chain — and reported
`WRN leaks found: 1`, reddening `linux / lint` (`mk/security.mk:40` Error 1). The next main run
(#46785560900, head `a6679bd79`) scanned 1561 commits and reported "no leaks found": the
offending commit lived in a PR branch that was squash-merged and deleted between the two runs.
Measured locally at main `a6679bd79`: a main-only clone (1414 commits) is clean, the full-ref
clone scan finds 47 findings none of which is an ancestor of `origin/main`, and
`--log-opts "HEAD --first-parent"` scans 1283 commits with rc=0. The gate's verdict therefore
depends on which side branches happen to be open at run time — refs that never landed on main
cannot be fixed and make main's lint nondeterministic. GitHub issue: #4992.

## What Changes

- `_secret-scan-history` in `mk/security.mk` passes `--log-opts "HEAD --first-parent"` to
  gitleaks: the scan reads the landing chain of the checked-out head (main's squash-merge chain
  on a main run, the rebased branch chain on a PR run) instead of every ref in the checkout.
- `scripts/secret_scan_self_test.py` uses the same scoped invocation and gains a scope control:
  a credential planted on a side branch that never merges into HEAD must NOT red the scoped
  scan, while the unscoped `--all` scan of the same repo reds it — both directions asserted.
- `tests/test_secret_scan.py` pins the scope flag in the make recipe and the side-branch
  control in the self-test source.
- `.github/workflows/pipeline.yml` comment and the `secret-scan-history` help line state the
  landing-chain scope so the documented contract matches the command.

## Impact

- Affected specs: none previously required scan scoping; this change adds the requirement.
- Affected code: `mk/security.mk`, `scripts/secret_scan_self_test.py`, `tests/test_secret_scan.py`,
  `.github/workflows/pipeline.yml`.
- Affected GitHub state: none beyond the new gate behaviour; #4992 body mirrors this goal.
