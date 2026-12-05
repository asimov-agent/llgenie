# Tasks: serve-reserve-argv-pin

- [x] Write the GIVEN/WHEN/THEN scenario that names the emitted argv as the observable.
- [x] Add `test_a_card_below_the_reserve_offloads_no_layers_in_the_argv` to
  `tests/test_llgenie_serve.py`, driving the real launch path with a fake `llama-server`
  and asserting both the reserve and `-ngl 0`.
  (proven: `~/llama-gguf-tools/.venv/bin/python3 -m pytest tests/test_llgenie_serve.py -q` rc=0, 257 passed)
- [x] Validate the change with the OpenSpec CLI and check every task.
  (proven: `make -s openspec-validate NAME=serve-reserve-argv-pin` rc=0)
- [x] Document the change: agent-wiki note plus its `docs/changes.d` fragment, and
  regenerate `CHANGES.md` from the fragments.
  (proven: `make -s changes-index` rc=0, `make -s check-docs` rc=0)
- [x] Measure the targeted suite and the gates on this tree.
  (proven: `~/llama-gguf-tools/.venv/bin/python3 -m pytest tests/test_llgenie_serve.py -q` rc=0, 257 passed; `make -s lint` rc=0; `make -s changes-index` rc=0; `make -s check-docs` rc=0)
