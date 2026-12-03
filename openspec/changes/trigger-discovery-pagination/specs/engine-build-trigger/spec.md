## ADDED Requirements

### Requirement: Dispatch discovery and push-group holder lookup page the engine-build run list

`scripts/engine_build_trigger.py` SHALL identify dispatched producer runs and the run holding the
global `engine-build-push` group by reading the engine-build workflow's own run list page by page,
bounded by `LIST_FALLBACK_PAGES`, instead of one page of the repo-wide run list.

#### Scenario: a dispatch queued past the first page is still known before it is dispatched

- **WHEN** `_existing_run_ids` is called and a `workflow_dispatch` engine-build run exists only on a
  later page of the engine-build workflow's run list
- **THEN** that run id is in the returned set, so the before/after diff does not mistake a queued
  sibling for the run the trigger itself dispatched

#### Scenario: a holder deep in the list is named as the stall cause

- **WHEN** `_push_group_holder` is called and the in-progress `workflow_dispatch` engine-build run
  carrying a display title sits on a page past the first
- **THEN** that run id is returned, so an expired cell reports `stalled_behind` with a real holder

#### Scenario: the scan is bounded and self-terminating

- **WHEN** either read pages the workflow's run list
- **THEN** it reads at most `LIST_FALLBACK_PAGES` pages, and a page whose run count is 0 ends the
  scan early instead of costing further calls

- **Test:** `tests/test_engine_build_trigger.py::test_dispatch_discovery_reads_a_run_queued_past_the_first_page`, `tests/test_engine_build_trigger.py::test_the_push_group_holder_is_found_deep_in_the_workflow_list`, `tests/test_engine_build_trigger.py::test_discovery_paging_stops_at_the_first_empty_page`
