# 2026-12-07 — a full record tracker no longer reddens the auto-merge lane

Issue #6355, landed by PR #6356. The sweep writes its own verdicts as one `[sweep <stamp>]` comment on the
rolling record tracker #2652. The tracker is
permanent, so it fills.

## What was measured

At `origin/main` `c800cc458`: `gh api repos/asimov-agent/llgenie/issues/2652 --jq .comments` returns
**2500**, and the sweep's post answers `GraphQL: Commenting is disabled on issues with more than 2500
comments (addComment)`. main run **47732804135** ended `make: *** [mk/bots.mk:379: auto-merge-recheck]
Error 1` / `##[error]Process completed with exit code 2` while every PR it evaluated was deferred
correctly — the failure was the diary, not the decision.

## Decisions

- `scripts/auto_merge.py` now chooses the tracker before writing: `COMMENT_CAP = 2500`,
  `tracker_comment_count()`, `record_tracker()` rotate to an open tracker carrying the same
  `sweepers: rolling record tracker` title, and `new_tracker()` files a successor (rendered through
  `scripts/issue_body.py::render`, registered in `PRODUCERS`) when none has headroom.
- The record post is wrapped in `try/except SystemExit`: a refusal prints the record to the run log
  with a `WARN` line and the sweep exits 0. The record is evidence, never a gate — the merge decision
  is untouched.
- `scripts/issue_body.py::PRODUCERS` gained `("scripts/auto_merge.py", "tracker_body")`, so a
  successor tracker is written in the repository's one issue shape.

## Status

`pytest tests/test_auto_merge.py -k "record or tracker"` → 12 passed; `make -s check-issue-bodies`
and `make -s lint` → rc 0. The lane's proof that the record can no longer redden `main` is the next
green auto-merge run on `main`.
