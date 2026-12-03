## Why

`scripts/engine_build_trigger.py` identifies the producer runs it dispatched by diffing the run
list before and after the dispatch, and it names the run holding the global `engine-build-push`
group by reading that same list. Both reads take ONE page of the repo-wide list:
`repos/<repo>/actions/runs?per_page=100` — the 100 newest runs across **every** workflow, out of
40000 measured on 2026-12-03. Issue #5044 fixed exactly this assumption for the verdict fallback
(producer run 46970136453, PR #5013, repo-wide page 4); the discovery and holder reads were left
behind and carry the same blind spot (issue #5045).

The consequence is not cosmetic. A dispatch that is still queued behind the push group is absent
from the "before" snapshot, so the trigger's before/after diff mislabels whichever run it does
see, and `_push_group_holder` reports the gate free while a push run is in progress several pages
deep — the stall is then attributed to nothing, and the wave's cells expire against the
`FANOUT_MAX_MINUTES` bound with no holder named.

## What Changes

- Dispatch discovery (`_existing_run_ids`) and push-group holder lookup (`_push_group_holder`) read
  the engine-build workflow's OWN run list, page by page up to `LIST_FALLBACK_PAGES`, stopping at
  the first empty page — the same bounded scan the #5044 verdict fallback uses.
- A single shared helper, `_paged_run_ids(repo, gh, select)`, carries the paging so the two reads
  cannot drift apart again; the filter stays in the jq, so the pagination is the only change.
- Tests model a page-sized list, so a run that exists only past page 1 is proven to be found and
  the number of pages read is asserted rather than assumed.

## Impact

- Affected specs: `engine-build-trigger` (modified: dispatch discovery and push-group holder
  lookup)
- Affected code: `scripts/engine_build_trigger.py`, `tests/test_engine_build_trigger.py`,
  `docs/ARCHITECTURE.md`, `agent-wiki/2026-12-03-trigger-discovery-pagination.md`
- Reuses the `LIST_FALLBACK_PAGES` bound and the `endpoint=` seam added by #5044; no other lane,
  constant or exit code changes.
