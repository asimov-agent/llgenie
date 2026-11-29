# approval-verdict-deciding-run-3174 — cite the CI run that judged the head, not the approving job's own run (issue #3174)

## Why

`scripts/auto_merge.py::approve()` (line 533) and `announce_merge()` (line 663) interpolate
`GITHUB_RUN_ID` as the run that decided the PR. `.github/workflows/auto-merge.yml` is a
`workflow_run` workflow on `main`, so that environment variable is the **auto-merge job's own run
at the base commit** (measured 25/25 at `main=11681f11b4b1d28a79764fdb25c8d13bf228af2e`: PR #3153
head `dce53cdc…`, APPROVED body cites run `46211181984` whose `head_sha=246e4f9a…` is the base).
The body claims "the tree I judged is `<head>`, decided by run `<own-run>`" — true about a tree
the run never measured. #1273/#1619 require a citable verdict; #2035/#2288 gate the other two
citable-verdict surfaces; this one is still ungated and is the declaring verdict of every sampled
merged PR.

## What Changes

1. The `make auto-merge` step forwards the deciding run id —
   `DECIDING_RUN_ID: ${{ github.event.workflow_run.id }}` — through the `auto-merge` make target (as
   `DECIDING_RUN_ID="$(DECIDING_RUN_ID)" python3 scripts/auto_merge.py ...`)
2. `deciding_run()` verifies the forwarded id against the Actions API: it must be a
   `completed`/`success` run whose `head_sha` equals the reviewed head. An unverifiable id is
   **never cited** — the verdict says there is no single deciding run instead of inventing one.
3. On the recheck/local path (no forwarded id) the script resolves the newest concluded-green
   `pull_request` run at the judged head; with none, the text says "no single deciding CI run".
   `GITHUB_RUN_ID` is removed from both citable surfaces.
4. A negative control test plants the old shape — `GITHUB_RUN_ID` naming a run at a different
   (base) head — and asserts the posted approval/announcement never cites it; the positive test
   asserts the cited id is the green run at the judged head. Existing citable-regex assertions stay.

## Capabilities

- **approval-verdict**: an APPROVED review body and a merge-announcement comment cite only a
  run whose `head_sha` is the tree they judged and whose conclusion is `success`; no approving
  workflow's own id is ever called the deciding run.

**Not covered:** backfilling or correcting the 25 already-merged PRs' review bodies (history is
immutable); the ci-verdict and acceptance-tick verdict surfaces are already gated by #2035/#2288
and are untouched.

## Impact

No gate, test, permission or workflow trigger is weakened. The merge decision itself is unchanged;
only the provenance text of two durable records is made re-fetchable.

Issue: #3174
