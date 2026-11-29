# 2026-11-29 — The registry-change dedupe search carries `is:issue` (#3167)

## What was verified

- Scheduled `registry-sync` run `46211627486` (`workflow_dispatch`, head
  `11681f11b4b1d28a79764fdb25c8d13bf228af2e`, job `141186450510`) logged at step line 1621:
  `gh api -X GET search/issues -f q=repo:asimov-agent/llgenie "registry-sync-changes: 2026-11-27T21:39:02Z" in:body state:open failed: gh: Query must include 'is:issue' or 'is:pull-request' (HTTP 422)`,
  then `make: *** [mk/engines.mk:169: sync-change-issue] Error 1`. #2848's search-based dedupe was
  incomplete, not missing: only the mandatory scope qualifier was absent.
- `scripts/registry_change_issue.py::_marker_issue` now sends `... in:body state:open is:issue`.
  The marker, repo scope, `in:body`, `state:open`, the PR-hit filter, the exact-marker read-back
  and the loud failure path are unchanged; no gate, schedule or trigger was touched.
- Negative control: the new behavioural test
  `test_the_dedupe_search_carries_the_scope_qualifier_the_api_requires` uses a `gh` stand-in that
  enforces the API's scope rule. Against the pre-fix query (`git show HEAD:scripts/...` at base
  `11681f11`) in `ghcr.io/asimov-agent/llgenie/test:5e0bae123ac9` it fails `1 failed, 13 passed`
  with the logged `HTTP 422` → `SystemExit ... filing memory`; on the fix `14 passed`.
- Live scoped search at the fix head succeeds (no 422):
  `gh api -X GET search/issues -f q='repo:asimov-agent/llgenie "registry-sync-changes: 2026-11-27T21:39:02Z" in:body state:open is:issue'`
  → `total_count 1`, item #3167. The product's exact-marker read-back correctly REJECTS that hit:
  #3167 quotes the marker as prose but does not carry the `<!-- registry-sync-changes: … -->`
  comment, so the dry change-path step returns `would create one issue` (rc=0) rather than
  updating it. A board-wide search for `registry-sync-changes: in:body is:issue state:open`
  returns only #3167 — there is no open marker-bearing issue at head, so a LIVE dedupe hit cannot
  be produced without filing a synthetic issue. The dedupe UPDATE path is therefore proved
  behaviourally by the unit test's marker-bearing fixture; the live hit is owned by the first
  post-merge sync run.

## Decisions

- Add only the missing `is:issue` qualifier; do not re-order, broaden or weaken the query
  (#2848's `in:body` search and its `pull_request` filter stay authoritative).
- Pin the shape behaviourally, not by exact full-string text: the test asserts the required terms
  as a subset and that a marker-bearing issue is updated over REST with no `issue create`.
- The non-dry step in `.github/workflows/registry-sync.yml:168-175` runs on `main` after merge;
  the fix head is proved with the dry variant plus a live search, so no issue body is overwritten
  by this lane.

## Status

Implemented for #3167 in one atomic commit on `agent/issue-3167-dedupe-is-issue`, opened as one
ready-for-review PR closing the issue (never hand-merged by this lane). The full scheduled
`registry-sync` step's green row is owned by the first post-merge run on `main`.
