# Security tracker reads the whole board (issue #5003, PR #5004)

**What was measured.** The scan lane files one issue per `(source, advisory, package)` marker, but the
lookup that decides "already filed?" was a single newest-first page:
`gh issue list --label security --state open --limit 200` (`scripts/security_issues.py:470`), and the
closed reconcile read had the same cap (`:491`). On 2026-12-02 the newest published reports carried
2,371 issue-eligible advisories, 1,049 open issues carried a marker, and the read saw 200 of them:
796 advisories that already had an issue were re-filed, and 51 advisories the newest scan no longer
reported stayed open because the clear loop cannot close what it cannot see.

**Key decisions.**
- Pagination mirrors `scripts/bot_claims.py::paginate_open_issues`: 100 rows per page until a page
  comes back short. `_board_rows(repo, state, label)` is now the only board read, so the open read,
  the closed scan-evidence read and the no-fix rollup read all walk the whole tracker.
- One marker key owns one issue. `board_index()` returns the canonical (lowest-numbered) issue plus
  the extras; `apply` closes the extras with a comment naming the canonical issue and the run.
- A clear is only evidence if it names the scan: the closing comment is now
  `No longer reported by the latest scan (<run_url>) at <sha>`, and `make security-issues` takes
  `SHA=<head sha>` the way `security-issues-reconcile` already did.
- `make check-security-issues` refuses a single-page board read, so the blind spot cannot return.

**Status.** The board is now paginated, duplicates collapse, and closes carry run + sha. The scan
lane's own failure at `mk/security.mk:62` (`security-scan-images`, exit 2) is a separate defect —
until it runs green, no reconciliation happens at scale; the root cause is tracked under #2967.
