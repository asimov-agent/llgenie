# Tasks: vehicle-head-cache

- [x] Write the per-head record (schema `vehicle-cache/1`) with head sha key, closing PR, newest check-run id, check set, and measurement date — `load_vehicle_cache`/`save_vehicle_cache` in `scripts/audit_acceptance_ticks.py`; proven by `test_the_cache_is_written_atomically_with_a_date_and_method` (rc=0, `~/llama-gguf-tools/.venv/bin/python3 -m pytest tests/test_audit_acceptance_ticks.py -q`).
- [x] Read the record instead of querying GitHub when the head and its closing PR are unchanged and the record is inside the TTL — `cache_usable` + `head_checks_cached`; proven by `test_a_second_run_reads_the_head_from_cache_not_from_github` (the fixture's `check_runs` is emptied for the second run and the verdict is unchanged).
- [x] Re-read a head whose check set could have changed: a new head sha (moved PR) or an expired record is measured again — proven by `test_a_moved_head_is_never_answered_from_the_cache` and `test_a_cache_entry_closed_out_by_the_ttl_is_re_read`.
- [x] Never trust a record that failed to read — `checks: null` stays out of the denominator (`test_a_stale_record_never_rescues_an_unreadable_head`).
- [x] Print the cache age and the reused/read split, and store `measured_at` + `vehicle_cache` in the roster — `audit()` report block.
- [x] Wire `make audit-ticks` to `--vehicle-cache "$(AUDIT_OUT)/vehicle-cache.json"` and expose `--cache-ttl-hours` (default 6.0 h).
- [x] Document the leg in `docs/BOTS.md`, index the dated note in `docs/changes.d/`, and record it in `agent-wiki/2026-12-05-vehicle-head-cache-5912.md`.
- [x] Gates before push: `make -s lint`, `make -s changes-index`, `make -s check-docs`, `make -s check-wiring`, `make -s openspec-validate NAME=vehicle-head-cache`, and the audit unit module all exit 0 at this branch's head.
