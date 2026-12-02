# 2026-12-02 — the history secret scan reads the landing chain (#4992, PR #4994)

## What was verified

- Main's `linux / lint` reds and greens itself depending on which bot refs are open: run
  #46728758690 (head `51c0b2e8a`) scanned 1554 commits and reported `leaks found: 1`; run
  #46785560900 (head `a6679bd79`) scanned the same gate with 1561 commits and reported none. A
  main-only clone (1414 commits) scans clean at both heads; the full-ref clone scan finds 47
  findings, none of which is an ancestor of `origin/main` — they live on refs like `pr/2082`,
  `prh/2082`, `ghpr/1269`, `live/pr2082`, `pr2357`.
- Fix: `--log-opts "HEAD --first-parent"` on the pinned gitleaks `git` invocation in
  `mk/security.mk`. Measured at head `623b77ac1`: 1294 commits scanned, no leaks, rc=0.
- The self-test (`scripts/secret_scan_self_test.py`) proves both directions of the scope: a
  credential planted on a `leak-side` branch that never merges into HEAD is invisible to the
  scoped scan (exit 0) and still caught by the unscoped scan (exit 1). `make secret-scan-self-test`
  rc=0.
- `tests/test_secret_scan.py` pins the flag in the recipe and the control in the self-test source:
  10 passed rc=0.

## Key decisions

- Scoping beats allowlisting: AGENTS.md's own rule forbids allowlisting a real value, and deleting
  every stale bot ref (#4993) is hygiene, not the gate fix. The landing chain is exactly what
  "committed to this repository" means for squash-merged main.
- The scope control asserts the unscoped scan ALSO finds the side-branch plant — otherwise "the
  scan read nothing" would masquerade as "the scan read the right thing".

## Status

PR open against `main`; CI lanes are the verdict. Out of scope, filed as #4993: pruning the stale
bot refs themselves.
