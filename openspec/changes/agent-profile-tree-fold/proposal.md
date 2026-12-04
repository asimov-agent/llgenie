# Change: fold the live profile behaviour back into the agents tree

## Why

Issues #3537, #3540, #3541: `make sync-agent-profile PROFILE=<p> CHECK=1` refuses to run for
`llgenie-planner`, `llgenie-pr-merge-conflict` and `llgenie-pr-reviever` because the tree
copies of five files are TRUNCATED versions of what the live Hermes profiles actually carry.
Sync is one-way (tree -> live), so a live-only edit that never landed in the repo turns the
tree into the stale rulebook: the drift alarm (#928) keeps re-filing, and the versioned
behaviour under `agents/` no longer describes what the bots do.

Measured 2026-12-04 against `origin/main` `161b30ef2` and the live profiles under
`~/.hermes/profiles/`:

- `agents/llgenie-planner/bin/red_head_dispatch.py`: live adds a `TERMINAL` status set
  (`done`, `cancelled`, `archived`) and guards `_complete` with a try/except so a refusing
  card is reported, not fatal (live 16433 b vs tree 16116 b).
- `agents/llgenie-planner/skills/productivity/teams-meeting-pipeline/SKILL.md`: live adds the
  opt-in `teams-pipeline` plugin install step and corrects the `run <job-id>` semantics
  (live 7668 b vs tree 7206 b).
- `agents/llgenie-pr-merge-conflict/skills/llgenie-pr-rebase/SKILL.md`: live adds the two
  re-anchor/retime rules (post-rebase new-head posting; a collision report is not a stop
  signal when the PR measures CONFLICTING/DIRTY) (live 89452 b vs tree 88967 b).
- `agents/llgenie-pr-merge-conflict/skills/llgenie-pr-rebase/references/hard-rules.md`: live
  carries the owner's 2026-11-29 supersession of the #1015 conflict-only clause (issue #3376)
  (live 31352 b vs tree 31177 b).
- `agents/llgenie-pr-reviever/skills/software-development/llgenie-pr-review/SKILL.md`: live
  carries the #3314 verdict-retraction section (`verdict=withdraw` on the wire, not prose)
  (live 111736 b vs tree 109403 b).

Every live delta is additive and was read line by line before folding; nothing is removed
from the tree copies (the additive-sync policy of the agent-config convention).

## What Changes

- Fold the five live files byte-identically into their `agents/<profile>/` paths, so the tree
  becomes the superset again.
- After the fold, `make -s sync-agent-profile PROFILE=<p> CHECK=1` on this host reports zero
  "would SHRINK the live profile" refusals for all three profiles, and a host sync makes the
  full check exit 0 (the remaining `missing in the profile` entries are provisioning gaps,
  fixed by the same sync the tool already offers).
- Record the fold in `agent-wiki/` with a dated note and the one-row `docs/changes.d/`
  fragment, per the documentation-is-part-of-the-change rule.

No script, workflow or gate logic changes — this is the repo's own behaviour record catching
up to the live fleet, which is exactly what issue #791 made `agents/` the home for.
