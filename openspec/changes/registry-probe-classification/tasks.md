# Tasks: registry-probe-classification

- [ ] Classify manifest-probe failures in `scripts/engine_image.py` (`manifest unknown` vs
      `registry unreachable`) and export the classifier so both gates use it.
- [ ] Retry an unreachable probe (bounded attempts, backoff) before any verdict in
      `scripts/check_engine_pins_published.py`; report `UNREACHABLE` refs separately from
      `NOT PUBLISHED`, with no `[select]`/`[aliasmove]` line for them.
- [ ] Judge registry reachability in `scripts/check_engine_launchers.py` through the same
      classifier instead of a bare container-runtime exit code.
- [ ] Name the inconclusive refs in the `registry-liveness` tracking-issue filer.
- [ ] Cover the seam hermetically in `tests/test_check_engine_pins_published.py` and
      `tests/test_check_engine_launchers.py` (stubbed probe, no network).
- [ ] Verify the proofs at the head: `pytest tests/test_check_engine_pins_published.py
      tests/test_check_engine_launchers.py tests/test_engine_image.py -q`, `make lint`,
      `make check-workflows`, `make check-wiring`, `make openspec-validate
      NAME=registry-probe-classification`, `make lane-preflight` — record each measured result
      in this file with `(proven: ... rc=0 ... at head <sha>)`.
