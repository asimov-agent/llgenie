# Tasks

- [x] Write the OpenSpec change (proposal, spec with Given/When/Then, this list)
- [x] Implement `scripts/wiki_lookup.py`: root resolution from the current checkout, BM25 index, graph expansion, `lookup`, `orient`, `neighbors`, `check`
- [x] Add `wiki-lookup`, `wiki-orient`, `wiki-neighbors`, `check-wiki-lookup` to `mk/gates.mk` with `##` help lines and `.PHONY` entries
- [x] Wire `make check-wiki-lookup` into `scripts/ci_unit.py` and classify it in `scripts/issue_bot_gates.py`
- [x] Put `scripts/wiki_lookup.py` in a `scripts/package-layers.json` group
- [x] Write `tests/test_wiki_lookup.py` covering: a query ranks a note, a graph neighbour expands with `via graph:`, an unmatched query exits 1, the root resolves from the cwd's checkout, and `check` reddens on a graph/tree mismatch
- [x] Update the unit-stage target count in the tests that pin it
- [x] Document the lane in `docs/BOTS.md` and regenerate the target table with `make bots-targets-index`
- [x] Name the targets in the `llm-wiki` skill, the profile that owns retrieval (the documentation-maintainer skill sits at its #6205 ceiling, so it is not grown here)
- [x] Record the lane in `agent-wiki/2026-12-09-wiki-lookup-worktree-6572.md` with its `docs/changes.d/` fragment, rebuild the index and the graph
- [x] Prove locally: `make wiki-lookup QUERY="lane preflight"`, `make wiki-orient`, `make check-wiki-lookup`, `make -s check-docs`, `make -s check-wiring`, `make -s check-agent-skills`, `make -s openspec-validate NAME=wiki-lookup-from-worktree`, the new tests
