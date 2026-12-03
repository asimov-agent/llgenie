# The pin-bump trigger expires the dispatches its own dead head queued (#5053)

## What was measured

On 2026-12-03 the Actions queue held **98 `engine-build` runs reported `pending` with `jobs: null`**,
oldest `2026-12-02T21:01:50Z` (15 hours deep), spread over six head shas:

| head sha | PR | superseded by |
|---|---|---|
| `453f9edbc4` | #5048 | `7a9f9399f8` |
| `e8676e4f27` | #5013/#5048 history | `7a9f9399f8` |
| `c45b707ff7` | #5013 | `1586f70017` |
| `8de22dc66d` | #5013 history | `1586f70017` |
| `7a9f9399f8` | #5048 live | - |
| `1586f70017` | #5013 live | - |

Four of them are heads a later push on the SAME PR replaced. Each push starts a new trigger run
because the group is keyed per head sha (issue #1831) with `cancel-in-progress: false` (#1102), so the
dispatches the previous head queued have no owner: nothing cancels them, the may-arm never re-dispatches
them, and the zero-job watchdog (#1410/#1704) deliberately never touches a run legitimately queued
behind a live holder. A lane therefore waits behind work its own push made obsolete — two heads per PR
times ~16 cells is 32 producer runs for one lane.

## The decision

Expiry belongs in the trigger, not in the watchdog: only the trigger knows which head is live. Before
joining the queue `check()` calls `expire_superseded_dispatches(repo, branch, head_sha)`, which

- reads the engine-build workflow's own run list **paged** (the #5044/#5045 lesson — a dispatch parked
  behind the global `engine-build-push` holder is invisible to a page-1 read) up to
  `LIST_FALLBACK_PAGES`, keeping rows with `status == "queued"` and `event == "workflow_dispatch"` and
  their `head_sha`/`head_branch`/`created_at`;
- classifies membership with the pure `superseded_queued_runs(runs, branch, head_sha)`: own branch,
  head sha different from the live one. Never queue position, never a run of the live head, never a
  row with no head sha;
- cancels each through `gh run cancel <id> --repo <repo>` and prints the roster
  (`[will] expired <n> dispatch(es) queued for superseded head(s) of <branch>`). `--dry` names them
  with `would-cancel` and touches nothing;
- classifies GitHub's `Cannot cancel a workflow run that is completed` as `already-concluded` — that is
  the desired end state, not a failure (#2600). Any other refusal is `refused`, reported and never
  retried.

`.github/workflows/engine-build-pr-trigger.yml` passes `HEAD=${{ github.event.pull_request.head.sha }}`
into `make engine-build-pr-trigger`, which forwards it as `--head`; a manual/dispatch run resolves the
head from the checkout.

## Status

`tests/test_engine_build_trigger.py` gained five cases (classifier membership, deep-in-the-list paging,
the `already-concluded` refusal, dry naming, and expiry-before-fan-out in a full `check()` run): 47
passed in the container unit battery. The 98 stale dispatches already queued by OTHER PRs' dead heads
are out of scope here — the sweep only runs inside a trigger run for its own branch — and are tracked
as its own issue.
