# Tasks: serve-memory-reserve

- [x] Create the OpenSpec change and the `serving-memory` capability spec.
  (proven: `make -s openspec-validate NAME=serve-memory-reserve` rc=0)
- [x] Add `reserve_bytes(pool_bytes, headroom_bytes=None)` and `RESERVE_MAX_POOL_FRAC`
  to `scripts/llgenie_serve.py`, floored at `OS_OVERHEAD` and clamped to half the pool,
  with the floor winning when the pool is smaller than it.
  (proven: `pytest tests/test_kv_quant_bytes.py -q` rc=0, 37 passed)
- [x] Route `kv_quant_for`, `gpu_offload_layers`, `context_kv_budget_bytes` and the
  `discover_top_tier` fit gate through it.
  (proven: `pytest tests/test_kv_quant_bytes.py -q` rc=0, 37 passed)
- [x] Pin the behaviour with hermetic tests: measured host, unmeasured floor, half-pool
  clamp, zero measurement, floor-versus-clamp, and the small-card offload.
  (proven: `pytest tests/test_kv_quant_bytes.py -q` rc=0, 37 passed, 6 new tests)
- [x] Document the change: agent-wiki note plus its `docs/changes.d` fragment.
  (proven: `make -s changes-index` rc=0, `make -s check-docs` rc=0)
- [x] Run the pre-push gates on this tree.
  (proven: `make -s lint` rc=0, `make -s check-docs` rc=0, `make -s openspec-validate NAME=serve-memory-reserve` rc=0)
