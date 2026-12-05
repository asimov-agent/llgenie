## Tasks

- [x] Write the proposal and the delta spec for `reasoning-effort-derivation`.
  (proven: `make -s openspec-validate NAME=reasoning-effort-derivation` rc=0)
- [x] Confirm `--reasoning-effort` exists at the pinned llama.cpp engine ref.
  (proven: `curl -s https://raw.githubusercontent.com/ggml-org/llama.cpp/779b413a673d8c05b3be7c7108bf5d5e45841f9b/common/arg.cpp | grep -oE '"--[a-z0-9-]*reason[a-z0-9-]*"'` lists `--reasoning-effort`)
- [x] Implement `reasoning_effort(meta, ctx, env=None)` in `scripts/llgenie_serve.py` and route the single reasoning site through it.
- [x] Register the `LLGENIE_REASONING_EFFORT` / `LLAMA_REASONING_EFFORT` seam in `scripts/env_seam.py`.
- [x] Cover the derivation, the narrow-window negative case, the template-does-not-read-it negative case, both seam spellings, and an unrecognised value with hermetic tests.
  (proven: `pytest tests/test_llgenie_serve.py tests/test_rename_llgenie_serve.py -q` rc=0, 264 passed)
- [x] Document the rule in `README.md`, add the dated `agent-wiki/` note and its `docs/changes.d/` row.
- [x] Pre-push proofs on this tree: lint, check-docs, changes-index, openspec-validate, openspec-tasks-check, targeted pytest — all rc=0.
