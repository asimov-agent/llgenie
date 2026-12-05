## Tasks

- [x] Write the proposal and the delta spec for `jinja-template-gate`.
  (proven: `make -s openspec-validate NAME=jinja-template-gate` rc=0, "Change 'jinja-template-gate' is valid")
- [x] Implement `jinja_template(meta, env=None)` in `scripts/llgenie_serve.py` and route the single `--jinja` site through it.
  (proven: `grep -c "jinja_template" scripts/llgenie_serve.py` rc=0 prints 2 — the definition and the call site)
- [x] Register the `LLGENIE_JINJA` / `LLAMA_JINJA` seam in `scripts/env_seam.py`.
  (proven: `pytest tests/test_rename_llgenie_serve.py -q` rc=0 — the seam-registry test walks every SEAMS row)
- [x] Cover the derivation, both override directions, the legacy alias, the empty seam, and the `build_command` branch with hermetic tests.
  (proven: `pytest tests/test_llgenie_serve.py tests/test_rename_llgenie_serve.py -q` rc=0, 263 passed)
- [x] Rewrite the stub chat templates that asserted `--jinja` into realistic Jinja templates instead of deleting the assertions.
  (proven: `pytest tests/test_llgenie_serve.py -q` rc=0 with the `--jinja` assertions at their original lines intact)
- [x] Document the rule in `README.md`, add the dated `agent-wiki/` note and its `docs/changes.d/` row.
  (proven: `make -s changes-index` rc=0 (1204 fragments), `make -s check-docs` rc=0, `make -s lint` rc=0)
- [x] Pre-push proofs measured on this tree: lint rc=0, check-docs rc=0, changes-index rc=0, openspec-validate rc=0, targeted pytest rc=0 (263 passed).
