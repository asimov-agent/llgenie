## 1. Spec first

- [x] 1.1 Created the change with `make openspec-new NAME=registry-change-dedupe-is-issue-3167`
      and wrote `proposal.md`, `specs/registry-change-dedupe/spec.md` and this `tasks.md` BEFORE
      touching the implementation.

## 2. Fix the query shape

- [x] 2.1 Added the `is:issue` scope qualifier to the marker search in
      `scripts/registry_change_issue.py::_marker_issue`, leaving the marker, `in:body` and
      `state:open` terms and the loud failure path unchanged.

## 3. Behavioural recurrence guard

- [x] 3.1 Added a unit test whose `gh` stand-in enforces GitHub's search-scope rule (the same
      HTTP 422 as run 46211627486), asserts the query contains the required terms as a subset,
      and asserts a marker-bearing issue is updated, not re-filed.
- [x] 3.2 Proved the negative control: the new test FAILS on the pre-fix query and PASSES on the
      fix, with both counts recorded in the #3167 finish comment.

## 4. Record and verify

- [x] 4.1 Added the dated `agent-wiki/` note, its `docs/changes.d/` fragment and the rendered
      `CHANGES.md` index row; `make check-docs` is green at the fix head.
- [x] 4.2 `make openspec-validate NAME=registry-change-dedupe-is-issue-3167`,
      `make openspec-tasks-check`, `make lane-preflight` and the targeted pytest all rc=0 at the
      fix head; the dry `sync-change-issue` step completes green at the fix head with no 422 and
      no live marker-bearing open issue exists to UPDATE (that hit is owned by the first
      post-merge sync). One atomic commit carries this change; the ready-for-review PR closing
      #3167 is opened from it after the push.
