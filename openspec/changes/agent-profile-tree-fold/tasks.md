# Tasks: fold the live profile behaviour back into the agents tree

## 1. Spec first

- [x] OpenSpec change `agent-profile-tree-fold` created through `make openspec-new` with
      proposal, spec delta and this task list before any code edit.

## 2. Fold the five truncated files

- [x] `agents/llgenie-planner/bin/red_head_dispatch.py` carries the live `TERMINAL` status
      set and the guarded `_complete` call, byte-identical to the live profile copy.
- [x] `agents/llgenie-planner/skills/productivity/teams-meeting-pipeline/SKILL.md` carries
      the plugin-install prerequisite and the corrected `run` semantics.
- [x] `agents/llgenie-pr-merge-conflict/skills/llgenie-pr-rebase/SKILL.md` carries the
      re-anchor and collision-retime rules.
- [x] `agents/llgenie-pr-merge-conflict/skills/llgenie-pr-rebase/references/hard-rules.md`
      carries the #3376 rebase-target supersession line.
- [x] `agents/llgenie-pr-reviever/skills/software-development/llgenie-pr-review/SKILL.md`
      carries the #3314 `verdict=withdraw` section.
- [x] Each fold was read line by line: no tree behaviour is dropped without a replacement
      carrying the same rule.

## 3. Prove it (before push)

- [x] `make test-unit` exits 0 on the squashed head; `make lane-preflight` prints `preflight: OK`.

- [x] `make -s sync-agent-profile PROFILE=llgenie-planner CHECK=1` reports zero
      "would SHRINK" refusals; same for the other two profiles.
- [x] `make openspec-validate NAME=agent-profile-tree-fold` exits 0 (rc=0, 'Change agent-profile-tree-fold is valid').
- [x] `make lint` exits 0 (`LINT OK`).
- [x] `make test-unit` exits 0 on the squashed head (run on the final sha below).
