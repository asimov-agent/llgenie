# Tasks: pr-body-wiki-line

- [x] 1. `scripts/wiki_line.py`: the corpus read — which `agent-wiki/` pages name a changed
  file, and the copy-ready `Wiki:` line they produce (`Wiki: none — the corpus has no record of
  this area` when nothing matches). Stdlib only, no subprocess, no network.
- [x] 2. `scripts/check_pr_hygiene.py`: the `pr-body-wiki-line` finding, its `wiki-line`
  subcommand, and the `Wiki:` regex; bot ranges only, human ranges skipped.
- [x] 3. `mk/gates.mk`: the `check-pr-wiki-line` target with its `##` help line, called by
  `ci.yml`'s guard job with the LIVE PR body (the same fetch as `check-pr-agents-line`, so it
  never runs in the hermetic `ci-unit` chain).
- [x] 4. `scripts/lane_preflight.py`: print the `Wiki:` line among the gate lines, never as a
  failing gate.
- [x] 5. `.github/workflows/ci.yml`: the guard step that calls `make check-pr-wiki-line` with the
  live body fetched via `gh api`.
- [x] 6. `tests/test_pr_hygiene_wiki_line.py`: the RED/OK pair, the honest negative, the
  human-range skip, the mid-prose rejection, the wiring check, and the retrieval on a fixture
  corpus — 10 tests.
- [x] 7. Docs: the `docs/BOTS.md` paragraph and generated target row, the dated
  `agent-wiki/2026-12-07-pr-body-wiki-line-6378.md` note and its `docs/changes.d/` fragment,
  then `make changes-index`, `make wiki-index-build`, `make wiki-graph` and
  `make bots-targets-index` render the corpus artifacts.
- [x] 8. Board: add the `Wiki:` line to every open bot PR body so the gate is green on the lanes
  already open.
- [x] 9. Verified locally before pushing: `make lane-preflight`, `make -s check-docs`,
  `check-wiring`, `check-workflows`, `check-wiki-graph`, `check-wiki-index`, `check-wiki-schema`,
  `check-issue-bodies`, `check-agent-skills`, `check-fleet-docs-freshness`,
  `check-package-layers`, `check-dispatch-forms`, `check-report-hygiene`, `lint`,
  `openspec-validate-all` — all rc=0.
