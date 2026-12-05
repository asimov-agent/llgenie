# Tasks: parallel-slot-derivation

- [x] Create the OpenSpec change and the `serving-parameters` capability spec.
  (proven: `make -s openspec-validate NAME=parallel-slot-derivation` rc=0)
- [x] Implement `parallel_slots` in `scripts/llgenie_serve.py` and call it from
  `build_command`.
  (proven: `~/llama-gguf-tools/.venv/bin/python3 -m pytest tests/test_llgenie_serve.py -q` rc=0, 249 passed)
- [x] Pin override, MTP pin, fit and no-fit with hermetic tests.
  (proven: `~/llama-gguf-tools/.venv/bin/python3 -m pytest tests/test_llgenie_serve.py -q` rc=0, 249 passed)
- [x] Re-anchor the one test that asserted the size threshold to the derivation.
  (proven: `~/llama-gguf-tools/.venv/bin/python3 -m pytest tests/test_llgenie_serve.py -q` rc=0, 249 passed)
- [x] Document the rule in README and record the change (agent-wiki + changes.d row).
  (proven: `make -s changes-index` rc=0, `make -s check-docs` rc=0)
- [x] Run the pre-push gates on this tree.
  (proven: `make -s lint` rc=0, `make -s check-docs` rc=0,
  `make -s openspec-validate NAME=parallel-slot-derivation` rc=0)
