---
type: record
date: 2026-12-09
issue: 6564
status: reviewed
---

# Publishing legs log in to GHCR with the owner PAT (issue #6564)

## What was verified against the spec

`openspec/changes/ghcr-publish-credential/specs/ghcr-publish/spec.md`: the three legs the issue
names (`publish-agent-image.yml`, `engine-build.yml`, `registry-liveness.yml`) now use
`secrets.BUMP_TOKEN` as `github.repository_owner` with an empty-secret guard, and
`make check-workflows` fails a job-token GHCR login. Four scenarios are mirrored in
`tests/test_workflows_valid.py`.

## Key decisions

The pattern is the scanner lane's (PR #6567, issue #5006). `ci.yml` stays on the job token (its
same-repo pull_request push policy, issue #155). `security-images.yml` is a recorded exemption until
PR #6567 lands; the gate fails a stale exemption, so the first rebase after that merge removes it.
The #413-era test that pinned the job token (the PAT then lacked `write:packages`) now pins the PAT.

## Current status

Implemented on `feat/ghcr-publish-credential-6564`. The last acceptance item (lanes green on `main`
after the switch) is only provable after the merge.
