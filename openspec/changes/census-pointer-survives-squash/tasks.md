# census-pointer-survives-squash

- [x] `scripts/check_architecture_census.py`: `main_remote_refs()` + `pointer_is_orphaned(sha)`, wired into `check()` with a finding that names the sha and the squash; skipped when no `origin/main` ref exists
- [x] `tests/test_architecture_census.py`: three fixtures replaying the squash in a real scratch git repo
- [x] `docs/ARCHITECTURE.md`: census re-pinned to `a55a452df` with the counts measured there
- [x] `mk/gates.mk`: the `check-architecture-census` help line states the reachability requirement
- [x] `agent-wiki/` note + `docs/changes.d/` fragment, and `make changes-index` re-rendered
- [x] Pre-push proofs run in this worktree: `pytest tests/test_architecture_census.py` (15 passed), `make check-docs` (rc=0), `make lint` (rc=0), `make check-wiring` (rc=0), `make openspec-validate NAME=census-pointer-survives-squash` (rc=0)
