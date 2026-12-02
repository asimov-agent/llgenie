# Tasks: registry-probe-classification

- [x] Classify manifest-probe failures in `scripts/engine_image.py` (`manifest unknown` vs
      `registry unreachable`) and export the classifier so both gates use it.
      (proven: pytest tests/test_check_engine_launchers.py -q rc=0 '23 passed' at head fbb0605cd39f77e107e54eff95531341239fd00b)
- [x] Retry an unreachable probe (bounded attempts, backoff) before any verdict in
      `scripts/check_engine_pins_published.py`; report `UNREACHABLE` refs separately from
      `NOT PUBLISHED`, with no `[select]`/`[aliasmove]` line for them.
      (proven: pytest tests/test_check_engine_pins_published.py -q rc=0 '59 passed in 13.52s' at head fbb0605cd39f77e107e54eff95531341239fd00b)
- [x] Judge registry reachability in `scripts/check_engine_launchers.py` through the same
      classifier instead of a bare container-runtime exit code.
      (proven: pytest tests/test_check_engine_launchers.py -q rc=0 '23 passed' at head fbb0605cd39f77e107e54eff95531341239fd00b)
- [x] Name the inconclusive refs in the `registry-liveness` tracking-issue filer.
      (proven: make check-workflows rc=0 'actionlint clean' at head fbb0605cd39f77e107e54eff95531341239fd00b)
- [x] Cover the seam hermetically in `tests/test_check_engine_pins_published.py` and
      `tests/test_check_engine_launchers.py` (stubbed probe, no network).
      (proven: pytest tests/test_check_engine_pins_published.py tests/test_check_engine_launchers.py -q rc=0 '82 passed in 12.31s' at head fbb0605cd39f77e107e54eff95531341239fd00b)
- [x] Verify the proofs at the head: `pytest tests/test_check_engine_pins_published.py
      tests/test_check_engine_launchers.py -q` 82 passed rc=0; `make lint` rc=0 'LINT OK';
      `make check-workflows` rc=0; `make check-wiring` rc=0 '456 make targets, CI calls 165 of them';
      `make openspec-validate NAME=registry-probe-classification` rc=0 'Change registry-probe-classification is valid';
      live fleet sweep `ENGINE_PINS_ALIAS=1 make -s check-engine-pins-published ALL=1` rc=0
      'every committed engine image (29) is published and every arch alias and engine :latest matches its committed tag'
      at head fbb0605cd39f77e107e54eff95531341239fd00b.
