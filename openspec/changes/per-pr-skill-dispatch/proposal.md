# Proposal: per-pr-skill-dispatch

## Why

The 2026-11-30 00:34 planner tick loaded the per-PR tick step and still collapsed about thirty concluded reds into two cards. The skill text loaded above that step still says a lane with zero running tasks takes one red, a same-named failure is one assignment, and a board of reds is one shared cause. The tick follows that skill. This change rewrites those paragraphs. It is cut from current `origin/main`.

## What Changes

- `agents/llgenie-planner/skills/llgenie-bot-orchestration/SKILL.md` says a lane under 10 takes the next unowned concluded red, one card per pull request. A generator batch stays one assignment. Acceptance, acceptance-body, and commit-checkbox failures do not. Collapse to one tracker only for the shared-gate case (`ci-scope` published no scope decision). The planner does not tick a box and does not push `main`.
- `references/red-signal-triage.md` says each unticked acceptance box is that pull request's write-back, and a stale-base rebase is not the remedy once the head already contains `origin/main`.
- `tests/test_per_pr_skill_dispatch.py` pins both files.

## Impact

- Affected specs: `per-pr-skill-dispatch`
- Affected code: the planner orchestration skill and the new test
- Affected docs: `agent-wiki/`, `docs/changes.d/`
