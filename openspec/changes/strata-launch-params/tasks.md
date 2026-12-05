# Tasks: strata-launch-params (issue #245)

- [x] Read the pinned engine's own fit table (`data/vendor/strata/setup.py`: `UD_FIT_KV_BYTES`,
  `UD_FIT_RUNTIME_MIB`, `UD_FIT_MTP_MIB`, `--low-ram` choices) and port the constants verbatim.
- [x] Add the KV derivation to `scripts/context_policy.py`: `declared_kv_policy`,
  `kv_bytes_per_token`, `kv_room_bytes`, `kv_operator_override`, `kv_placement`, `kv_line`
  (measured: `grep -c "def kv_placement" scripts/context_policy.py` = 1).
- [x] Mirror the #244 rule in `findings()` so a declared `kv_policy` must match the rendered
  launch (measured: `make -s check-context-policy` rc=0, "18 engine skill(s)").
- [x] Declare `kv_policy: derived` on the Strata skill and give its `pre_launch` the env
  indirection for `--context`, `--kv`, `--kv-streaming`, `--low-ram`; mark the residency flags
  `(operator-only)`.
- [x] Export the derived values in `scripts/llgenie_serve.py` before exec and print the
  placement on `--dry` (measured: `grep -c 'os.environ\["LLGENIE_KV"\]' scripts/llgenie_serve.py` = 1).
- [x] Register the `LLGENIE_KV`/`LLAMA_KV` seam in `scripts/env_seam.py` (the census test
  `tests/test_rename_llgenie_serve.py` requires every seam to appear in the sources).
- [x] Regenerate the frozen params: `make -s generate-engine-params ENGINE=strata` rc=0, and
  `make -s check-engine-skill-flags` rc=0 ("20 documented flags, every one emitted or marked
  operator-only").
- [x] Hermetic tests for every spec scenario: 24 GiB card resident, 16 GiB card differs,
  stepped-down window, mmap for oversized weights, `LLGENIE_KV` pin, unknown type refused,
  frozen params carry the indirection, serve path exports what it printed
  (measured: `pytest tests/test_context_policy.py tests/test_strata_download.py -q` rc=0,
  55 passed).
- [x] Documentation: `agent-wiki/2026-12-05-strata-launch-params-245.md` + its
  `docs/changes.d/` row; `make -s check-docs` rc=0.
- [x] Gates before the push: `make -s lint`, `make -s openspec-validate NAME=strata-launch-params`,
  `make -s openspec-tasks-check`, `make -s changes-index`.
