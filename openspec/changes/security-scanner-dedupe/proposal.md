# Proposal: security-scanner-dedupe

## Why

`scripts/security_issues.py` keys its idempotence on `source:advisory:package` — the scanner is part
of the lookup key — so one advisory in one package reported by both trivy and grype files TWO open
issues. The module docstring promises "one issue per (advisory, package) — never one per scan run",
and the `issue_findings` comment claims "one issue per (advisory, package), even across scanners",
but the key contradicts both. Measured on the live board (2026-12-04, `gh api
'repos/asimov-agent/llgenie/issues?state=open&labels=security&per_page=100'` pages 1-11): 1050 open
security issues, 999 distinct (advisory, package) keys, and 37 keys carried by two issues each —
e.g. CVE-2026-45447 in openssl as #4505 (grype) and #4504 (trivy). GitHub issue: #5066.

## What Changes

- The board index groups by `(advisory, package)` instead of `(source, advisory, package)`: the
  canonical issue for an advisory+package is the lowest-numbered open issue carrying any marker for
  it, and the other rows are the duplicates `apply` already knows how to close with a pointer
  (issue #5003's duplicate path, now catching cross-scanner duplicates too).
- A merged issue carries EVERY scanner marker it stands for: when `apply` updates an issue whose
  body already holds a marker from another scanner (or whose duplicate group holds one), the new
  body contains all markers, so neither scanner re-files on the next scan. `body_for` gains an
  `extra_markers` parameter that renders them directly after the first line.
- `reconcile` (the merge-close guard, issue #1693) matches closed scan-evidence issues by
  `(advisory, package)` against ANY marker in their body, so a merged issue is reopened if either
  scanner still reports it.
- `make check-security-issues` gains guards: the dedupe key must not contain the scanner source,
  and a body built with extra markers must round-trip every marker through `MARKER_RE`.
- The board read pages through the issues REST endpoint (`repos/<repo>/issues?state=…&labels=…&page=N`): `gh issue list` has no `--page` flag (measured, gh 2.106.1), so the CLI form crashed the real lane instead of paginating. `security_bumps.matched_issues` looks up the dedupe key, so the bump PR closes the canonical issue whichever scanner filed it.
- `make security-dedupe` is a new one-off command (issue #5066 acceptance): it merges the 37
  existing duplicate pairs now — fold each extra's markers into the canonical body, comment the
  merge link, close the extras with `state_reason=duplicate` — instead of waiting for the next
  scheduled scan run.

## Impact

- Affected specs: `security-issue-dedupe` (new requirement).
- Affected code: `scripts/security_issues.py`, `tests/test_security_issues.py`.
- Affected GitHub state: 37 duplicate security issues close on the next scan run; the canonical
  issues gain the second scanner's marker.
