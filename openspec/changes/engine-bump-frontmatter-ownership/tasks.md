## Tasks

- [x] Locate the abort path: `scripts/engine_bump.py:184` raises SystemExit on a missing frontmatter key
- [x] `_edit_frontmatter` creates an absent owned key in place, anchored after the key it describes
      (`OWNED_KEYS`, `ANCHOR_AFTER`, `_frontmatter_block`, `_key_at`)
- [x] The bump reports every key it created on stdout
- [x] `tests/test_engine_bump.py` covers: missing key created, insertion position, body bytes preserved,
      existing key edited in place, a non-owned key still refused (measured:
      `~/llama-gguf-tools/.venv/bin/python3 -m pytest tests/test_engine_bump.py -q` rc=0, 83 passed)
- [x] Document the lane decision: `agent-wiki/2026-12-07-engine-bump-frontmatter-ownership-6501.md` and
      `docs/changes.d/2026-12-07-engine-bump-frontmatter-ownership-6501.md`, corpus regenerated
      (`make -s changes-index`, `make -s wiki-index-build`, `make -s wiki-graph`, `make -s wiki-log-append`)
- [x] Verify before push: `make -s lint` rc=0, `make -s check-docs` rc=0, `make -s check-wiki-index` rc=0,
      `make -s check-wiki-graph` rc=0, `make -s check-wiki-schema` rc=0, `make -s check-engine-params` rc=0,
      `make -s check-wiring` rc=0, `make -s check-conflict-markers` rc=0,
      `NAME=engine-bump-frontmatter-ownership make -s openspec-validate` rc=0
