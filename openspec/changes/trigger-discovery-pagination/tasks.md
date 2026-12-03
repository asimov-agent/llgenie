## Tasks

- [x] Add `_paged_run_ids(repo, gh, select)` to `scripts/engine_build_trigger.py`: pages
  `workflows/<ENGINE_BUILD_WORKFLOW>/runs` up to `LIST_FALLBACK_PAGES`, stops on an empty page, and
  returns the matching ids.
- [x] Re-point `_existing_run_ids` at the helper (dispatch discovery).
- [x] Re-point `_push_group_holder` at the helper (push-group stall attribution).
- [x] Extend the `tests/test_engine_build_trigger.py` fake-gh fixture with `page_size` and
  `in_progress_ids` so page slicing and the status filter are modelled, not assumed.
- [x] Add the three spec scenarios as tests and run the whole trigger file.
- [x] Document the paging in `docs/ARCHITECTURE.md` next to the #5044 paragraph.
- [x] Write `agent-wiki/2026-12-03-trigger-discovery-pagination.md` and its `docs/changes.d`
  fragment, then regenerate `CHANGES.md`.
- [x] Verify before pushing: `pytest tests/test_engine_build_trigger.py` rc=0,
  `make -s check-wiring` rc=0, `make -s check-docs` rc=0, host `make -s lint` rc=0,
  host `make openspec-validate NAME=trigger-discovery-pagination` rc=0,
  host `make -s lane-preflight` reports `preflight: OK`.
