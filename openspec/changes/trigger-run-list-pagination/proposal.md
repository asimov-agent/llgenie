## Why

`scripts/engine_build_trigger.py` waits for the producer runs it dispatches, and when a producer
404s on the single-run endpoint it re-resolves the id from the run LIST (`_run_verdict`,
`scripts/engine_build_trigger.py:169`, the #2059 fix). That fallback reads one page only:
`repos/<repo>/actions/runs?per_page=100` — the 100 newest runs across **every** workflow, out of
40000 measured on 2026-12-03. A producer that is still queued behind the engine-build push group
hours after its dispatch is not in that window, so the fallback answers nothing and the trigger
reports a poll race that never happened.

Measured 2026-12-03 on PR #5013 head `e8676e4f27a22894dd85a5f5739dff6a1cb52dee`, trigger run
46969560803: `FAIL engine=ollama arch=vulkan: wait bound (240 min) expired - producer run
46970136453 never concluded, last status 404`. That run resolves on the live API
(`gh api repos/asimov-agent/llgenie/actions/runs/46970136453` -> `status=pending`), it sits on
page 4 of the repo-wide list and on page 1 of the engine-build workflow's own list. Twenty-one
cells of that wave failed the same way (issue #5044).

## What Changes

- The 404 fallback resolves the producer id from the engine-build workflow's OWN run list, paging
  a bounded number of pages (`LIST_FALLBACK_PAGES = 6`) instead of the first page of the repo-wide
  list.
- The scan stops at the first empty page, so a genuine "run does not exist" still returns the
  recorded `404` verdict rather than an empty dict.
- Tests cover a producer found only past the first page, and a producer no page resolves.

## Impact

- Affected specs: `engine-build-trigger` (modified: the producer verdict fallback)
- Affected code: `scripts/engine_build_trigger.py`, `tests/test_engine_build_trigger.py`,
  `docs/BOTS.md`, `agent-wiki/2026-12-03-trigger-run-list-pagination.md`
- Deferred to issue #5045: the same first-page assumption in `_existing_run_ids` and
  `_push_group_holder`.
