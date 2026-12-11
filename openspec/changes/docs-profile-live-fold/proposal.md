## Why

Issue #6371: the Karpathy llm-wiki skill and the wiki-maintenance prose live only in the live Hermes
profile of the documentation lane. `make sync-agent-profile PROFILE=llgenie-documentation-maintainer
CHECK=1` on `main` at `2ef29b02c72c2a3982cc3dc4c0b8a850cacd3d8c` reported "2 of 33 file(s) differ"
with BOTH live copies larger (`SOUL.md` 24,180 b vs tree 23,389 b; `skills/llgenie-docs-maintainer/SKILL.md`
100,812 b vs tree 100,213 b), and the guard refused the sync: sync is one-way (tree → live), so a
live-only edit is a finding in `scripts/check_agent_profiles.py` and must be folded into the tree
(issue #791). Left unfolded, the lane's own instructions are not reproducible from the repo, and the
drift re-files itself every sweep.

## What Changes

- `agents/llgenie-documentation-maintainer/skills/llm-wiki/SKILL.md` is added: the Karpathy wiki skill
  the planner profile holds today, copied into the wiki lane with a "Repo mapping" section that binds
  each Karpathy layer to the file and the `make` target that maintains it (issue #6371's title).
- The live-only wiki guidance is folded into the tree copies of `SOUL.md` and
  `skills/llgenie-docs-maintainer/SKILL.md`: the `make wiki-schema-baseline` stage of the wiki gate,
  `make check-fleet-entity-pages` beside `make check-wiki-entities`, the field-name/worktree-cwd/lint-scope
  traps of the merge-state seam, and the "fold to the *measured* live md5" wording.
- The live SKILL's recovery advice "use `gh run rerun <id> --failed`" is **removed**, not folded: it
  contradicts the CI-discipline rule (issue #2701, `make check-ci-discipline`) that forbids queue-pumping.
  The tree states the sanctioned shape instead — file the drift, push the re-pin, keep the PR open.
- Two redundant restatements in the SKILL are compressed so the folded file stays under
  `SKILL_MAX_CHARS = 100_000` (`scripts/agents_budget.py`), and the SOUL stays at its grandfathered
  180 lines so the shrink-only ratchet (`data/agents-budget-baseline.json`) does not redden.
- After the fold, `make sync-agent-profile PROFILE=llgenie-documentation-maintainer` (with `FORCE=1`,
  the documented bypass for a deliberate compression) makes the live profile byte-identical to the tree,
  and `CHECK=1` reports no diff.

## Impact

- Affected code: `agents/llgenie-documentation-maintainer/SOUL.md`,
  `agents/llgenie-documentation-maintainer/skills/llgenie-docs-maintainer/SKILL.md`. No gate, target or
  script moves; the live profile is re-synced from the tree.
