## Tasks

- [x] Store the derived verdict (`judged_reds`, `unjudged`) with each head record in the vehicle cache
- [x] Add `cached_vehicle_reds()` and use it in the `notes` and `post` legs, with the roster rows as the fallback when the cache holds no record for a head
- [x] Give `notes` and `post` a `--vehicle-cache` flag and pass `$(AUDIT_OUT)/vehicle-cache.json` from `audit-ticks-notes` and `audit-ticks-post`
- [x] Cover the four scenarios hermetically: `python3 -m pytest tests/test_audit_acceptance_ticks.py -q` -> 32 passed, rc 0
- [x] `make openspec-validate NAME=vehicle-cache-notes-post` exits 0
- [x] `make lint`, `make check-wiring`, `make check-docs` exit 0 on the branch
