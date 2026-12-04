# One advisory in one package is one issue, whichever scanner found it (issue #5066)

## What was verified

Read from the live board, not from a local run. Paging every open issue labelled `security`
(1,050 rows, `per_page=100`, measured 2026-12-04) groups by the marker's
`(advisory, package)` pair: **1,008 distinct pairs, 37 of them carried by two open issues each.**
Every inspected pair is cross-scanner — e.g. #4053 `grype:CVE-2025-68973:keyboxd` beside
#4052 `trivy:CVE-2025-68973:keyboxd`, and #4505/#4504 for `CVE-2026-45447 openssl`.

The cause is in the tracker's grouping key, not the pagination fix (#5004 already made the board
read page-by-page): `Finding.key` is `source:advisory:package`, so trivy's report and grype's
report of the same advisory in the same package are two keys, and each files its own issue.

## Key decisions

- Identity is `(advisory, package)` (`Finding.dedupe_key`); the scanner stays only as provenance
  in the marker line and `## Technical`. A merged issue carries one marker line per scanner, so
  every scanner's own key finds it and neither re-files.
- The canonical issue is the lowest number carrying the pair (the rule #5003 already used for
  same-key re-filings). Duplicates close with a comment pointing at the canonical issue —
  `apply` already had that collapse loop; it just now runs on dedupe keys.
- `reconcile` reads ALL markers in a closed issue's body: a pair still reported by any scanner
  reopens; the clear loop closes only when no marker's pair is reported any more.
- The `check-security-issues` gate now fails if the dedupe key regains the scanner name or a
  merged body's extra markers stop round-tripping through `MARKER_RE`.

## Current status

`scripts/security_issues.py` groups the board by `dedupe_key`, merges marker sets at create and
update, and collapses the cross-scanner extras; `tests/test_security_issues.py` adds four tests
(one create for a pair, merged markers on the canonical, reopen by the other scanner, key shape)
and updates the plan test to the new key. The 37 existing duplicate issues close on the next
real `make security-issues` run, which merges their markers into the canonical bodies. See
issue #5066 for the goal and the PR for the implementation.
