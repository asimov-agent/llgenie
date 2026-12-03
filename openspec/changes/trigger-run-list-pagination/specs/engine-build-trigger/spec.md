## ADDED Requirements

### Requirement: The producer verdict fallback pages the engine-build run list

When the single-run endpoint 404s for a dispatched producer, `scripts/engine_build_trigger.py`
SHALL resolve that run id from the engine-build workflow's own run list, paging a bounded number
of pages, and SHALL keep the `404` verdict when no page resolves the id.

#### Scenario: a producer queued hours behind the lane is still resolved

- **WHEN** the single-run endpoint returns `{"status":"404"}` for a producer id and that id appears
  only on a later page of the engine-build workflow's run list
- **THEN** `_run_verdict` returns that page's `status`/`conclusion` and prints that the id was
  resolved from the paged list

#### Scenario: a run no page carries keeps the recorded 404

- **WHEN** the single-run endpoint 404s and no page of the engine-build run list carries the id
- **THEN** `_run_verdict` returns a verdict whose `status` is the literal `404`, so the expiry
  message names the poll race instead of an empty verdict

#### Scenario: the scan is bounded and self-terminating

- **WHEN** the fallback pages the list
- **THEN** it reads at most `LIST_FALLBACK_PAGES` pages, and a page whose run count is 0 ends the scan
  early instead of costing more calls

- **Test:** `tests/test_engine_build_trigger.py::test_a_producer_visible_only_on_a_later_page_resolves`, `tests/test_engine_build_trigger.py::test_the_fallback_pages_the_workflow_list_within_the_bound`, `tests/test_engine_build_trigger.py::test_a_producer_no_page_carries_keeps_the_404_verdict`
