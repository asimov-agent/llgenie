# Change: publish the agent image when a merge changes the agent wiring

## Why

`publish-agent-image.yml` is `workflow_dispatch` only. Nothing schedules it and no merge triggers
it, so `ghcr.io/asimov-agent/llgenie/agent:latest` is as fresh as the last human dispatch
(last publish: run 46387492045, 2026-11-30, main `483b38d29`). Every merge that touches agent
wiring moves the tree's agent source hash while `:latest` keeps pointing at the old image, so
`make agent-image-source-check` exits 2 and every agent-leg preflight reddens before any triage
runs (issue-bot runs 47479337579 / 47479335072, job 145546940553). A gate that depends on a manual
act nobody is scheduled to perform is a recurring red, not a defect that gets fixed (issue #5915).

## What Changes

- **ADDED**: `publish-agent-image.yml` gains a `push` trigger on `main`, path-filtered to exactly
  the inputs `ci_images.tag("agent")` hashes — the agent Dockerfile, the install/verification
  scripts it runs, the `agents/` lane tree, the `.hermes/skills` tree, and the test-image inputs the
  agent is built FROM. A merge that changes none of them triggers nothing.
- **ADDED**: the publish step stays idempotent, so a triggering merge whose hash is already on GHCR
  costs no build (this is `make publish-agent-image`'s existing behaviour, now exercised by a merge).
- **MODIFIED**: `scripts/check_ci_discipline.py`'s `AGENT_LANES` rationale for
  `publish-agent-image.yml` stops saying "on-demand dispatch only" and names the merge trigger;
  the workflow header states the same trigger surface.
- **UNCHANGED, and asserted**: the guard job still refuses an actor who is not the owner or a
  collaborator with write/maintain/admin before any secret is read, and
  `make agent-image-push-check` still proves the credential can push before the build (issue #335);
  `agent-image-source-check` still reads the `llgenie.agent.source` label back off the resolved
  image, so a publish that did not happen is still named (issue #2968).

## Out of scope

- Human dispatch stays, as the emergency override (issue #2935), including the `force` input.
- Engine image publishing stays in the engine-build producer (issue #1027).
