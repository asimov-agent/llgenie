# Change: read the whole security board so filings stop duplicating and cleared findings close

## Why

`make security-issues` decides what the tracker already holds from one newest-first page: `gh issue list --label security --state open --limit 200` (`scripts/security_issues.py:470`), and the reconcile read of closed issues has the same cap (`:491`). Measured 2026-12-02: the newest published scan reports 2,371 issue-eligible advisories, 1,049 open issues carry a finding marker, and the read sees 200 of them. So 796 advisories that already have an issue are re-filed as new issues on every run, and 51 advisories the newest scan no longer reports stay open forever because they sit outside the window (issue #5003).

A board that reads only its newest 200 rows cannot drain: the clear loop can only close an issue it can see, and the create loop cannot tell a new advisory from a finding it filed last week.

## What Changes

- The board read pages through the tracker (`per_page=100`, page by page, until a short page) for both the open and the closed scan-evidence reads, mirroring `scripts/bot_claims.py::paginate_open_issues`.
- One marker key maps to one issue: the lowest-numbered issue is canonical, and every extra open issue with the same key is closed with a comment naming the canonical issue and the run that collapsed it.
- The clearing comment names the run URL and the measured sha: `No longer reported by the latest scan (<run_url>) at <sha>`, so a close carries the scan that proved the finding gone.
- `make security-issues` takes `SHA=<head sha>`, and `security-scan.yml` passes it (as `security-issues-reconcile` already does).
- `make check-security-issues` fails when the board read is a single newest-first page again, and the duplicate collapse and the clearing comment are covered by the unit suite against the stub tracker.

## Not covered

- Rebuilding base/engine images with patched apt/pip snapshots is issue #4984.
- Pruning superseded GHCR registry tags is issue #4986.
