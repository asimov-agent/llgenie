# Tasks — test-fleet-memory-stub-port-race

- [x] 1. Publish the stub's bound port atomically (`mkstemp` + `os.replace`).
- [x] 2. Extract `_wait_for_port` so it waits for a non-empty, parseable value with a 15 s deadline and liveness check.
- [x] 3. Add behaviour tests for atomic publish, empty-then-filled wait, and dead-stub failure (Given/When/Then markers in each body).
- [x] 4. Run `make test-unit` and `make lint` green; every task ticked, no skipped tests.
- [x] 5. Verify `make openspec-validate NAME=test-fleet-memory-stub-port-race` exits 0.
- [x] 6. Record a dated `agent-wiki` note, its `CHANGES.md` row, and open one ready-for-review PR closing #3261.
