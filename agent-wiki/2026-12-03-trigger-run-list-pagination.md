# The trigger's 404 fallback pages the engine-build run list (#5044)

## What was measured

`scripts/engine_build_trigger.py` awaits the producer runs it dispatches. When the single-run endpoint
answers 404, the #2059 fallback re-resolves the id from the run LIST — one page only:

```python
raw = _gh(repo, "?per_page=100", "--jq",
          '.workflow_runs[] | select((.id|tostring) == "%s") | {status, conclusion, completed_at}'
          % run_id, gh=gh)      # scripts/engine_build_trigger.py:169
```

That list is the repo-wide, newest-first list of EVERY workflow: 40000 runs measured on 2026-12-03.
Measured on PR #5013 (head `e8676e4f27a22894dd85a5f5739dff6a1cb52dee`, trigger run 46969560803):

- `gh api repos/asimov-agent/llgenie/actions/runs/46970136453` → `status=pending` (the run exists)
- the same id is absent from pages 1-3 of `actions/runs?per_page=100` and present on **page 4**
- it is on **page 1** of `actions/workflows/engine-build.yml/runs?per_page=100`
- the trigger printed, for 21 cells: `FAIL engine=ollama arch=vulkan: wait bound (240 min) expired -
  producer run 46970136453 never concluded, last status 404`

So a dispatch queued hours behind the `engine-build-push` group (issue #917's serialised matrix) was
reported as a poll race that never happened.

## The decision

The fallback reads the engine-build workflow's OWN run list — the window the trigger itself fills — and
pages up to `LIST_FALLBACK_PAGES = 6` of it. The jq emits the page's run count first, so a page past the
end of the list ends the scan instead of costing another call; the bound keeps a pathological head from
turning every 20-second poll into an unbounded crawl. When no page carries the id, the recorded `404`
verdict is returned unchanged, so the expiry message still names the poll race rather than a build
result.

`_existing_run_ids` and `_push_group_holder` still read the first page only; they are filed as the
linked side issue (#5045), not folded into this change.

## Current status

`tests/test_engine_build_trigger.py` carries three hermetic cases: a producer visible only on page 4
resolves and the resolution line names the page and the workflow-scoped endpoint; the scan issues
exactly pages 1..6 and stops at the bound; a run no page carries still expires as `last status 404 …
not a build result`. The dispatch, wait bound, terminal branches and holder logic are unchanged.
