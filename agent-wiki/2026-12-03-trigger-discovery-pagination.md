# Dispatch discovery and the push-group holder page the engine-build run list (#5045)

## What was measured

Issue #5044 fixed the trigger's 404 *verdict* fallback. Two reads in the same file were deliberately
left out and filed as the linked side issue:

```python
def _existing_run_ids(repo, gh):
    raw = _gh(repo, "?per_page=100", "--jq",
              '.workflow_runs[] | select(.event == "workflow_dispatch") | '
              'select(.path == ".github/workflows/engine-build.yml") | .id | tostring', gh=gh)
```

and the same one-page shape in `_push_group_holder`. Both read the **repo-wide** list, newest-first
across every workflow (40000 runs measured on 2026-12-03). Measured on PR #5013 (head
`e8676e4f27a22894dd85a5f5739dff6a1cb52dee`, trigger run 46969560803): producer run 46970136453 sits on
**page 4** of `actions/runs?per_page=100` and on **page 1** of
`actions/workflows/engine-build.yml/runs?per_page=100`.

That has two consequences for the trigger:

- `_existing_run_ids` is the before/after diff around the dispatch. A producer already dispatched but
  deeper than 100 engine-build runs is invisible, so the diff can mislabel it as brand new and the
  wait bound starts from the wrong baseline.
- `_push_group_holder` answers "who holds the global `engine-build-push` group" when a cell's wait
  bound expires. With a one-page read it returns `""` for a holder that is really queued deeper, and
  the failure message blames nothing (`no push-group holder reported`), which is exactly the
  unreadable failure #1704/#1410 exist to avoid.

## The decision

Both reads now share one helper, `_paged_run_ids(repo, gh, select)`, that walks the engine-build
workflow's own run list (`actions/workflows/engine-build.yml/runs`) up to `LIST_FALLBACK_PAGES = 6`
and stops at the first empty page. The jq emits `[page length, matched ids...]`, so termination is
decided from the payload itself and never from a missing call. `_paged_id_page` is conservative: a
payload that is not that array shape (a stub, a bare id list) is treated as a full page of ids, never
as "the list ends here" — hiding a queued producer is the failure this change exists to remove.

The filter stays in jq rather than in Python, so dispatch discovery and holder lookup cannot drift
into two different notions of "an engine-build run".

## Current status

`tests/test_engine_build_trigger.py` gained three hermetic cases on the discovery path: a dispatch
visible only past the first page is found and counted (`page_size=3`, pages 1..4 read), an
in-progress holder deep in the list is returned rather than reported as absent, and the scan stops at
the first empty page instead of running to the bound. The dispatch step, the wait bound, the terminal
branches and the #5044 verdict fallback are unchanged. `pytest tests/test_engine_build_trigger.py`
reports 42 passed on this branch.

Issue: [#5045](https://github.com/asimov-agent/llgenie/issues/5045) — PR:
[#5047](https://github.com/asimov-agent/llgenie/pull/5047)
