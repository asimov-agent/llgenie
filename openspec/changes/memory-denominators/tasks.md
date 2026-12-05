# Tasks: memory-denominators (issue #5924)

- [x] `scripts/detect_server.py` exposes `system_ram_bytes()` as the single host-RAM reader
  (proven: `grep -c "def system_ram_bytes" scripts/detect_server.py` rc=0 prints 1)
- [x] `detect_card_ram_bytes()` falls through to it and keeps the seam override, so the card
  and system answers differ on a discrete-card host
  (proven: `pytest tests/test_detect_server.py -q` rc=0 32 passed)
- [x] `scripts/llgenie_serve.py::read_total_ram_bytes()` delegates; the duplicated sysctl /
  /proc/meminfo reader is gone from the serve module
  (proven: `python3 -c "import re,sys; sys.exit(0 if not re.search('hw.memsize', open('scripts/llgenie_serve.py').read()) else 1)"` rc=0)
- [x] `mtp_depth_for_card(None)` resolves through the card detector, not the system figure
  (proven: `pytest tests/test_llgenie_serve.py -q` rc=0 253 passed)
- [x] Each decision's docstring names its denominator (card vs host RAM)
  (proven: `grep -cE "system_ram_bytes|detect_card_ram_bytes" scripts/llgenie_serve.py` rc=0 prints 11)
- [x] Hermetic tests cover the derivation and its override
  (proven: `pytest tests/test_llgenie_serve.py tests/test_detect_server.py -q` rc=0 285 passed)
- [x] No gate, tick or test is weakened: the old system-RAM fallback test is re-anchored to the
  card seam and still asserts depth 3 for a 32 GiB card
  (proven: `pytest tests/test_llgenie_serve.py -q -k test_mtp_depth_for_card_falls_back_to_card_ram_seam` rc=0 1 passed)
- [x] README states the two denominators; a dated agent-wiki note and a `docs/changes.d/` row
  index the change
  (proven: `make -s changes-index` rc=0, `make -s check-docs` rc=0)
- [x] `make -s openspec-validate NAME=memory-denominators` passes before the push
  (proven: rc=0, "Change 'memory-denominators' is valid")
