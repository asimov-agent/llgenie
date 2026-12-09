## Why

The auto-merge lane reads how many comments a rolling-record tracker has before writing its
diary comment (`scripts/auto_merge.py::tracker_comment_count`, `::record_tracker`). It assumes
`gh issue view --json comments` returns a **number**. Measured 2026-12-08 with gh 2.106.0 it
returns the **comment objects** — `gh issue view 2652 --json number,comments,state` answers
`{"comments":[{...}]}` — so `int(info.get("comments", 0) or 0)` raises

```
TypeError: int() argument must be a string, a bytes-like object or a real number, not 'list'
```

and `make auto-merge-recheck` exits 2. That is the failure in main runs 47952723772, 47951232576
and 47948708202: the lane that arms and lands every green PR dies before it looks at one.

## What Changes

- One `comment_count(value)` helper accepts both shapes GitHub has ever returned — an integer
  count and a list of comment objects — and is the only place the tracker's comment count is read.
- `tracker_comment_count` and `record_tracker`'s candidate scan use it instead of
  `int(i.get("comments", 0) or 0)`.
- No change to the cap semantics: a closed or unreadable tracker still reports `COMMENT_CAP`.

## Impact

- Modified: `scripts/auto_merge.py` (tracker headroom read).
- Affected surfaces: the `auto-merge` workflow's recheck job, `mk/bots.mk:379`.
- No new capability; one defect in an existing lane's data read.
