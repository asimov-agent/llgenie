# Auto-merge verdicts cite the run that judged the head (#3174)

Implements **#3174** (pipeline defect). Measured at `origin/main=12d4f1ce227eb991ec933764c5a83156619bce08`
(fresh fetch 2026-11-29T03:45Z; the audit measured `11681f11b4b1d28a79764fdb25c8d13bf228af2e`).

## Problem

`.github/workflows/auto-merge.yml` is a `workflow_run` on `main`: `github.event.workflow_run.id` is
the CI run that judged the PR head, but `GITHUB_RUN_ID` inside the job is the **auto-merge job's own
run at the base commit**. `scripts/auto_merge.py::approve` and `::announce_merge` both interpolated
that own id beside the reviewed head. The audit sampled the last 25 merged PRs — 25/25 APPROVED
bodies cited a run whose `head_sha` was not the reviewed head; e.g. #3153 head
`dce53cdc479dc6ea25a2172cc44b8b8c6dd7bb32` cited `46211181984`
(`name=auto-merge`, `event=workflow_run`, `head_sha=246e4f9a96aef507906c5eb4f771ee3c65648fd9`).
The text claimed "the tree I judged is `<head>`, decided by run `<own-run>`" — true of a tree that
run never measured. #1273/#1619 require a citable verdict, but this surface was ungated.

## Fix

- The `make auto-merge` step forwards `DECIDING_RUN_ID: ${{ github.event.workflow_run.id }}` and the
  `auto-merge` target passes it to the script as an environment prefix.
- `deciding_run()` cites an id only after reading it back with the Actions API and proving
  `head_sha == judged head`, `status == completed`, `conclusion == success`. On a scheduled recheck
  or local run (no forwarded id) it resolves the newest concluded-green `pull_request` run at that
  head; if none exists, the record says "no single deciding CI run" and cites nothing.
- `GITHUB_RUN_ID` is no longer read by any citable surface in `scripts/auto_merge.py`.

## Proof

The negative control was written first and run against the unfixed tree: 7 failures, including
"a run at another head was cited: … decided by run `99999999999`" and the announcement carrying
the same base-run id. After the fix the same selector reports 7 passed; the whole
`tests/test_auto_merge.py` file reports `131 passed` in docker image `llgenie/test:latest`
(`python -m pytest tests/test_auto_merge.py -p no:cacheprovider -q`, 264s). The guard asserts the
workflow/make seam, rejects a non-green run and a run at a different head, and keeps the #1619
citable-verdict regex assertion.

Real API measurement against the PR named in the audit: green `CI` run `46203204012` at #3153's
head (`conclusion=success`, `head_sha=dce53cdc479dc6ea25a2172cc44b8b8c6dd7bb32`) was found with
`gh api "repos/asimov-agent/llgenie/actions/runs?head_sha=$HEAD_SHA&event=pull_request"`. Calling the
fixed `deciding_run()` with real `gh`: `id=46203204012` → `cited='46203204012'`; `id=46211181984`
→ stderr `refusing to cite run 46211181984 as the deciding run: it measured 246e4f9a96ae, not
dce53cdc`, `cited=''` — the approving workflow's own base run is rejected. The historical 25/25
bodies cannot change; this measures the new decision on the same trees.

Deliberately not done: no backfill of the 25 historical review bodies, no gate weakened, no merge,
no push to `main`, no worktree pruned. Verification worktree:
`$HOME/.hermes/kanban/workspaces/t_acf69bbf/wt-3174` (left in place).
