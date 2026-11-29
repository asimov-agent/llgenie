## Why

`python3 scripts/registry_change_issue.py open --repo asimov-agent/llgenie` fails its own dedupe
search and files nothing. Scheduled `registry-sync` run `46211627486` (`workflow_dispatch`,
head `11681f11b4b1d28a79764fdb25c8d13bf228af2e`, job `141186450510`) logged at line 1621:

```
[registry-change] the dedupe search for 'registry-sync-changes: 2026-11-27T21:39:02Z' failed
(gh api -X GET search/issues -f q=repo:asimov-agent/llgenie "registry-sync-changes: 2026-11-27T21:39:02Z"
in:body state:open failed: gh: Query must include 'is:issue' or 'is:pull-request' (HTTP 422));
the filer cannot read its own filing memory, so it files nothing blind (#2848)
make: *** [mk/engines.mk:169: sync-change-issue] Error 1
```

GitHub's issue-search API refuses a query with no `is:issue` / `is:pull-request` scope. #2848
closed COMPLETED with a search-based dedupe (`in:body`, no 100-issue window), but the query it
landed omits that mandatory scope: the mechanism exists and is misspelled, not missing. A filer
that cannot read its marker back files nothing, so reviewers can no longer tell a new store review
from a duplicate.

## What Changes

- Add only the missing scope qualifier `is:issue` to the marker search query in
  `scripts/registry_change_issue.py::_marker_issue`; the marker, `in:body` and `state:open` terms
  stay byte-for-byte unchanged. The query is not broadened or weakened.
- Add a behavioural unit test whose `gh` stand-in enforces the real API's scope rule (the same
  422), then asserts the query carries all required terms and that a marker-bearing open issue
  still routes to `updated #N` over the REST body-update path instead of `issue create`. The
  assertion is a subset check over query terms, not an exact full-string match, and it fails on
  the pre-fix tree.
- Record the change as a dated note with its index fragment and as a ready-for-review PR closing
  #3167; prove at the fix head that the dry `sync-change-issue` path completes green with no 422.
  The live UPDATE hit is deferred to the first post-merge sync: at the fix head no open issue
  carries the HTML-comment marker (the board's only marker mention, #3167, is prose and is
  correctly rejected by the exact-marker read-back), and filing a synthetic issue to manufacture
  a hit is out of scope.

## Impact

- Affected specs: `registry-change-dedupe` (the marker lookup is a scoped issue search).
- Affected code: `scripts/registry_change_issue.py`, `tests/test_registry_change_issue.py`.
- Affected lanes: weekly `registry-sync`'s "State what changed in ONE issue" step
  (`.github/workflows/registry-sync.yml:168-175`, `mk/engines.mk:168-169`). No gate, schedule,
  trigger or search content is weakened.
