# test-fleet-memory-stub-port-race

## Why
`make ci-unit` on PR #3169's head `d780c0ec82` (linux/unit job `141243307434`, run `46227318881`) failed with `ValueError: invalid literal for int() with base 10: ''` at `tests/test_fleet_memory_gate.py:117`. The stub creates its port file with `open(path,"w")` and writes the port afterwards; the reader accepts `exists()` as "reported" and can read the empty file in between. The failure is in the test harness, not the product code under test, and can hit any runner.

## What Changes
1. The stub publishes its bound port atomically (`mkstemp` + `os.replace`), so the sentinel file never exists without its value.
2. `_wait_for_port` waits for a **non-empty, parseable** value rather than mere existence, with the same 15 s deadline and process-liveness check.
3. A behaviour test proves the reader waits through an empty-then-filled port file.

## Capabilities
- `fleet-memory-test-harness` — the socket-serving stand-in used by the fleet-memory gate tests.
