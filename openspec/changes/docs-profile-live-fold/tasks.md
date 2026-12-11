## 1. Measure the drift

- [x] `make -s sync-agent-profile PROFILE=llgenie-documentation-maintainer CHECK=1` on `origin/main`
  at `2ef29b02c72c2a3982cc3dc4c0b8a850cacd3d8c` reports "2 of 33 file(s) differ", live larger in both
  (SOUL 24,180 b vs 23,389 b; SKILL 100,812 b vs 100,213 b) with two `TRUNCATED?` warnings.

## 2. Fold the live text into the tree

- [x] `agents/llgenie-documentation-maintainer/skills/llm-wiki/SKILL.md` is added (21,573 b) with the
  Karpathy-layer mapping table, and `make -s sync-agent-profile PROFILE=llgenie-documentation-maintainer`
  writes it into the live profile (34 files copied and read back).

- [x] `agents/llgenie-documentation-maintainer/SOUL.md` carries the `make wiki-schema-baseline` stage.
- [x] `skills/llgenie-docs-maintainer/SKILL.md` carries the field-name/worktree-cwd/lint-scope trap
  sentence, the "*measured* current live md5" wording, `make check-fleet-entity-pages` next to
  `make check-wiki-entities`, and the no-rerun recovery rule (issue #2701) in place of the live
  `gh run rerun <id> --failed` advice.
- [x] The fold is rebalanced against the ratchet: the "check-docs green is not ci-lint green"
  paragraph (with its trailing-newline trap) moves to
  `agents/llgenie-documentation-maintainer/skills/llgenie-docs-maintainer/references/lint-and-gates.md`
  with a one-line pointer in `SKILL.md` (99,115 chars, under `SKILL_MAX_CHARS 100_000`), and the SOUL
  wiki bullet states `wiki-maintain` / `wiki-schema-report` / `check-wiki-schema` /
  `wiki-schema-baseline` / `wiki-links-report` / `check-wiki-graph` in four lines, keeping SOUL at 180
  lines.

## 3. Prove both gates on the folded tree

- [x] `make -s check-agents-budget` exits 0 ("14 file(s) over budget, 14 grandfathered row(s) … OK").
- [x] `make -s sync-agent-profile PROFILE=llgenie-documentation-maintainer` then `CHECK=1`
  reports "OK: 35 file(s) of agents/llgenie-documentation-maintainer match … byte for byte".
- [x] `make -s check-agent-profiles-ratchet`, `check-docs`, `check-wiring`, `check-agent-skills`,
  `check-wiki-schema` and `lint` all exit 0 on the same tree. The un-ratcheted
  `make -s check-agent-profiles` still reports live-longer findings for
  `llgenie-planner/skills/research/arxiv/scripts/search_arxiv.py` and
  `llgenie-status-keeper/SOUL.md` - neither belongs to this lane; both are carried by the
  cross-lane drift issue #3393.
