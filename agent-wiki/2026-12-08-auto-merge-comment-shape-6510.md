---
type: record
date: 2026-12-08
issue: 6510
pr: 6511
status: reviewed
---

# The auto-merge lane reads a tracker's comments in the shape gh returns (issue #6510)

## What was verified against the spec

`openspec/changes/auto-merge-tracker-comment-shape/specs/auto-merge-landing/spec.md` requires the
auto-merge lane to determine a rolling-record tracker's comment count from whatever shape `gh`
returns, and never raise when that value is a list of comment objects. Three scenarios, each with
Given/When/Then, are mirrored by tests:

- the object shape is counted as its length (`test_the_tracker_read_accepts_the_object_shape_gh_returns`);
- a bare integer count still counts (`test_a_bare_count_is_still_a_count`);
- a tracker reported at the cap still rotates the record to a sibling with headroom
  (`test_a_tracker_whose_comments_are_objects_still_rotates`).

## Key decision

One helper, `scripts/auto_merge.py::comment_count`, is the only place the tracker's headroom is
turned into a number. It accepts a list, a tuple, an integer, or nothing. The cap semantics are
unchanged: a closed or unreadable tracker still reports `COMMENT_CAP` (2500), so the record rotates
or files a successor exactly as before.

## Measured basis

Main runs 47952723772, 47951232576 and 47948708202 (2026-12-08) each failed on
`make auto-merge-recheck` with `TypeError: int() argument must be ... not 'list'`. With gh
2.106.0, `gh issue view 2652 --json number,comments,state` answers a list of comment objects, while
`gh api repos/asimov-agent/llgenie/issues/2652 --jq .comments` answers 2500. The lane died on its
first read, before it looked at a single pull request.

## Current status

Landed in PR #6511 against issue #6510; the lane's own gate is `make auto-merge-recheck`
(`mk/bots.mk:379`).
