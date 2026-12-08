# Proposal: wiki-skill-before-pr

## Why

`agent-wiki/` is 1,240 dated notes that nobody reads before a change. Measured at `origin/main`
`7f6b5f043` (the census in issue #6364): 1,240 records, 1,243 `docs/changes.d/` fragments, 0 entity
pages, 0 archive pages, 9 notes carrying a `[[wikilink]]`, 1,243 graph nodes / 1,252 edges with
1,229 notes having no outgoing link, and an `index.md` of 1,285 lines / 208 KB that no lane can
scroll. `make lane-preflight` (issue #1058) runs `lint`, `check-workflows`, `check-wiring`,
`check-docs`, `check-file-hygiene`, `check-pr-hygiene` and `openspec-tasks-check` — no wiki step.
The Karpathy `llm-wiki` skill that defines the method (read the schema, read the index, read the
log tail, then compile) lives in the planner profile's skill tree, not in the profile that owns
`agent-wiki/**` (`llgenie-documentation-maintainer`, `agents/manifest.json`), and no make target
invokes it. So the wiki's method is carried by the wrong profile and the wiki itself is never
consulted (issues #6192, #6186, #6189, #6343, #6369, #6370, #6371).

## What Changes

- **ADDED: orientation is a make target.** `make wiki-orient` prints Karpathy's resume protocol
  as a deterministic brief (contract, corpus census, graph census, topic map, the five most recent
  records, the log tail). `make wiki-context CHANGED=<paths>` returns the pages a lane should read
  for the area it is changing, ranked by Okapi BM25 over the corpus, then a one-hop walk of the
  note graph off the lexical hits, the two lists fused with reciprocal rank fusion — the hybrid
  shape the research on wiki-scale corpora converges on (issue #6364). `make check-wiki-orient`
  fails RED when the brief cannot be produced from a current index, log and graph artifact.
- **ADDED: the wiki step runs before a lane pushes.** `make lane-preflight` prints the wiki
  context for the files the lane touched, beside its gate lines (issue #6369).
- **ADDED: the wiki method is a leg.** `make wiki-maintain-agent` runs the deterministic stages
  (`make wiki-maintain`) and then Hermes inside the agent image with the `wiki-maintainer` skill
  and the `llgenie-documentation-maintainer` profile, writing the maintenance plan to
  `agent-wiki/_meta/`. It is wired to `.github/workflows/wiki-maintain.yml`, dispatch-only
  (issue #2701 forbids a clock on an agent lane), and the lane is added to
  `scripts/check_ci_discipline.py`'s `AGENT_LANES` roster with its rationale.
- **ADDED: the skill lives where the work is.** `llgenie-documentation-maintainer` carries
  `skills/research/llm-wiki/SKILL.md`, and `.hermes/skills/wiki-maintainer/SKILL.md` is the bot
  contract the leg preloads (`## Inputs`, `## Output`, `## Rules`, issue #475's skill roster).
- `scripts/ci_unit.py` runs `make check-wiki-orient`; `scripts/issue_bot_gates.py` classifies it
  as DEFERRED (issue #475).

## Impact

- Affected specs: none previously required wiki orientation; this change adds the requirement.
- Affected code: `scripts/wiki_orient.py` (new), `mk/gates.mk`, `mk/bots.mk`, `mk/agents.mk`,
  `scripts/ci_unit.py`, `scripts/issue_bot_gates.py`, `scripts/check_ci_discipline.py`,
  `.github/workflows/wiki-maintain.yml` (new),
  `agents/llgenie-documentation-maintainer/` (SOUL + skill), `.hermes/skills/wiki-maintainer/`,
  `tests/test_wiki_orient.py` (new), `docs/BOTS.md`.
- Affected GitHub state: issues #6369, #6370, #6371 (implemented) and #6364 (parent) stay open —
  this lane ships the orientation, the skill and the leg; the `Wiki:` PR-body line, the typed
  edges, the entity hubs and the Obsidian vault settings remain their own issues.
