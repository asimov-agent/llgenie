## 1. Renderer

- [x] `stamp` mode in `scripts/fleet_docs_freshness.py` re-derives the denominators and rewrites the
      measurement line and claim block in place (verified: `~/llama-gguf-tools/.venv/bin/python3 -m
      pytest tests/test_fleet_docs_freshness.py -q` rc=0)
- [x] `make fleet-docs-stamp` defined in `mk/gates.mk` with a `.PHONY` entry (verified:
      `make -s fleet-docs-stamp` rc=0)
- [x] `check-fleet-docs-freshness` findings name the repair target (verified:
      `make -s check-fleet-docs-freshness` rc=0)
- [x] `docs/BOTS.md` names the target in prose and the generated table is regenerated
      (`make -s bots-targets-index` rc=0)
- [x] a dated `agent-wiki/` record and its `docs/changes.d/` fragment exist (verified:
      `make -s check-wiki-schema` rc=0)

## 2. Verification before push

- [x] FAST gates green on this lane: lint, check-docs, check-wiki-index, check-wiki-graph,
      check-wiki-schema, check-conflict-markers, check-fleet-docs-freshness, check-wiring,
      check-issue-bodies (all rc=0 on this head)
- [x] `make openspec-validate NAME=fleet-stamp-renderer` exits 0
