# Live profile behaviour folded back into the tree (#3537, #3540, #3541)

**Issues:** [#3537](https://github.com/asimov-agent/llgenie/issues/3537),
[#3540](https://github.com/asimov-agent/llgenie/issues/3540),
[#3541](https://github.com/asimov-agent/llgenie/issues/3541)
**OpenSpec change:** `agent-profile-tree-fold` (capability `agent-profile-tree-sync`)

## What was verified

On 2026-12-04 against `origin/main` `161b30ef2`, `make -s sync-agent-profile PROFILE=<p>
CHECK=1` reported five tree copies truncated against the live Hermes profiles (planner,
pr-merge-conflict, pr-reviever). Each live delta was read line by line before folding:

- `agents/llgenie-planner/bin/red_head_dispatch.py` — live adds the `TERMINAL` status set
  (`done`, `cancelled`, `archived`) for the stale-merged sweep and a try/except around
  `_complete` so a refusing board reports instead of crashing the tick.
- `agents/llgenie-planner/skills/productivity/teams-meeting-pipeline/SKILL.md` — live carries
  the opt-in `teams-pipeline` plugin install and the corrected `run <job-id>` semantics.
- `agents/llgenie-pr-merge-conflict/skills/llgenie-pr-rebase/SKILL.md` — live carries the
  re-anchor rule (post the new head immediately; the planner times the re-anchor off it) and
  the collision-retime rule (a report from another lane is not a stop signal for a measured
  CONFLICTING/DIRTY PR).
- `agents/llgenie-pr-merge-conflict/skills/llgenie-pr-rebase/references/hard-rules.md` — live
  carries the owner's 2026-11-29 supersession of the #1015 conflict-only clause (#3376).
- `agents/llgenie-pr-reviever/skills/software-development/llgenie-pr-review/SKILL.md` — live
  carries the #3314 verdict-retraction section: a retraction is only done once a
  `verdict=withdraw` marker is on the wire at the same head.

After the fold all three profiles report zero `TRUNCATED?` refusals; the remaining
"missing in the profile" entries are provisioning gaps closed by the normal
`make sync-agent-profile` direction (tree -> live). PR: [#5899](https://github.com/asimov-agent/llgenie/pull/5899).
