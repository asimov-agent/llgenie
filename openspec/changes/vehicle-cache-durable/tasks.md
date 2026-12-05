## Tasks

- [x] Move the head cache out of the lane's gitignored `audit-out/` into a durable, repo-keyed root (`$LLGENIE_AUDIT_CACHE`, default `~/.cache/llgenie-audit/<owner>_<repo>/vehicle-cache.json`)
- [x] Raise the default TTL from 6 h to 72 h so a record from the previous sweep is still trusted
- [x] Print the cache write time and the age of the oldest reused record in the audit report
- [x] Drop the lane-local `--vehicle-cache` pin from `mk/bots.mk` so the legs resolve the durable default
- [x] Cover the scenarios hermetically: `python3 -m pytest tests/test_audit_acceptance_ticks.py -q` -> 32 passed, rc 0
- [x] `make openspec-validate NAME=vehicle-cache-durable` exits 0
- [x] `make lint`, `make check-wiring`, `make check-docs` exit 0 on the branch
