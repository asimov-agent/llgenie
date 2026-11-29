# Proposal: red-pipeline-dispatch

## Why

The 00:14 planner tick saw `check-pr-acceptance-body` fail on 30 of 31 open pull requests and collapsed them into one shared defect. The lanes that own those branches were not sent to fix them. A concluded failure at a pull request's head is that pull request's work. This change is cut from current `origin/main` and contains only that rule.

## What Changes

- `agents/llgenie-planner/prompts/llgenie-orchestrator-tick.md` step 4g dispatches each concluded acceptance, acceptance-body, or commit-checkbox failure to the owning lane. A check that is still `QUEUED` or `IN_PROGRESS` is not a failure. Collapse to one tracker only for a shared gate such as the 2026-11-08 ci-verdict / no scope-decision case. A lane under 10 cards is not finished. The planner does not tick a box and does not push main.
- `references/orchestrator-tick-contract.md` states the same rule.
- `tests/test_red_pipeline_dispatch.py` pins both files.

## Impact

- Affected specs: `red-pipeline-dispatch`
- Affected code: the planner tick prompt, the tick contract, and the new test
- Affected docs: `agent-wiki/`, `docs/changes.d/`
