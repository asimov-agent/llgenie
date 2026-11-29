## ADDED Requirements

### Requirement: The registry-change dedupe search carries a scope qualifier

The marker lookup SHALL query the GitHub issue-search endpoint with the mandatory scope qualifier
`is:issue` alongside the unchanged repo scope, the quoted dedupe marker, `in:body` and
`state:open`. It SHALL NOT broaden the search beyond that qualifier: PR bodies remain excluded by
the existing `"pull_request" not in h` filter and the exact-marker read-back.

#### Scenario: GitHub enforces the search scope rule

- **WHEN** `scripts/registry_change_issue.py::_marker_issue` searches for a marker with the
  repository, quoted marker, `in:body` and `state:open` terms, and the API refuses any query that
  lacks `is:issue` or `is:pull-request` with `HTTP 422`
- **THEN** the query sent contains `is:issue`, the search succeeds, and an open issue carrying the
  marker is found wherever it ranks in the board

#### Scenario: A marker-bearing issue still dedupes to an update

- **WHEN** the scoped search finds an open issue whose body carries this store's marker
- **THEN** `open_issue` routes through the REST body update and label re-queue and reports
  `updated #<n>`, and it does NOT create a second issue; when the search returns no issue it still
  creates exactly one

### Requirement: A regression test names the query-shape failure

The unit suite SHALL pin the scope qualifier behaviourally, by having the `gh` stand-in refuse an
unscoped search with the API's 422 and asserting the marker-bearing issue is updated rather than
re-filed. The test SHALL check the query contains the required terms as a subset and SHALL fail on
the pre-fix tree, so a correct query shape cannot regress unnoticed.

#### Scenario: The rule is applied to the old tree

- **WHEN** the new test runs against the pre-fix query (no `is:issue`) with the scope-enforcing
  stand-in
- **THEN** it fails at the dedupe assertion and no update to the marker-bearing issue occurs

#### Scenario: The rule passes with the fix

- **WHEN** the same test runs against the fixed query
- **THEN** it passes, the query contains `is:issue`, and the marker-bearing issue is updated
  exactly once with no `issue create` call
