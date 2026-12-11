# Tasks: wiki-skill-before-pr

- [x] 1. `scripts/wiki_orient.py`: corpus reader, BM25 + graph-hop + RRF retrieval, orientation
  brief, and the `check` verdict (missing schema/index/log/graph artifact or a graph behind the corpus).
- [x] 2. Make targets `wiki-orient`, `wiki-context`, `check-wiki-orient` in `mk/gates.mk` with `##`
  help lines and `.PHONY` declarations; `check-wiki-orient` added to the `scripts/ci_unit.py` roster
  and classified DEFERRED in `scripts/issue_bot_gates.py` (issue #475).
- [x] 3. `make lane-preflight` prints the wiki orientation line among its gates (`mk/agents.mk`,
  issue #6369).
- [x] 4. `make wiki-maintain-agent` + `_wiki-maintain-agent` in `mk/bots.mk`, preloading
  `-s wiki-maintainer,bot-unattended -p llgenie-documentation-maintainer` (issue #6370).
- [x] 5. `.hermes/skills/wiki-maintainer/SKILL.md` (Inputs/Output/Rules) and
  `agents/llgenie-documentation-maintainer/skills/research/llm-wiki/SKILL.md`; the SOUL names the
  wiki targets it owns (issue #6371).
- [x] 6. `.github/workflows/wiki-maintain.yml`, dispatch-only, rostered in `AGENT_LANES` and
  `DISPATCH_ONLY_LANES` with a rationale; `make check-ci-discipline` green.
- [x] 7. `tests/test_wiki_orient.py`: fixture corpus proving the brief, the ranking, the graph hop,
  and each RED verdict.
- [x] 8. Docs: `docs/BOTS.md` rows for the new targets + the dispatch-table entry; the
  `agent-wiki/` note and its `docs/changes.d/` row; `make changes-index` and `make wiki-index-build`.
- [x] 9. Gates at the final head: `make lint`, `make check-workflows`, `make check-wiring`,
  `make check-docs`, `make check-agent-skills`, `make check-ci-discipline`,
  `make check-wiki-orient`, `make check-wiki-index`, `make check-wiki-graph`,
  `make openspec-validate NAME=wiki-skill-before-pr`, `make lane-preflight`, `make test-unit`.
- [x] 10. Sync the implemented scope back into issues #6369, #6370, #6371 and parent #6364 so the
  issue bodies, this change and the code agree (no schedule claim on an agent lane).
