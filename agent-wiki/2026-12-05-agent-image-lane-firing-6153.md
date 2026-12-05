# The agent-image lane fires on every landing (issue #6153)

Date: 2026-12-05. OpenSpec change: `agent-image-lane-firing`. PR: this branch's PR against
`asimov-agent/llgenie:main`, closing issue #6153 (came from #5915 and the landing gate #5945).

## What was measured

- `gh api "repos/asimov-agent/llgenie/actions/workflows/publish-agent-image.yml/runs?per_page=20"`
  at head `91357167e`: 45 runs, every one `event=workflow_dispatch`. The newest is run 46387492045
  (2026-11-30T09:06:45Z). The `push` trigger added by PR #6146 (merge `ee7dfb29d8159819702f5c3866e8e09309a83860`)
  has produced zero runs.
- `git log -1 --format=%H -- containers/agent/Dockerfile <wiring paths>` on `origin/main`:
  `fadb7c4f23e9fd28bb37ab9d2f7cef0aaf517ce5` (`fix(agents): fold live profile behaviour back into the
  agents tree`, 2026-12-05T04:07Z) — earlier than the trigger merge, so the trigger has never had a
  qualifying merge.
- `git diff --name-only ee7dfb29d8 origin/main` lists workflows, `CHANGES.md`, `agent-wiki/` and
  `docs/changes.d/` only: no file in the agent wiring.

## Decision

A trigger cannot fire on the push that adds it, so the lane was given a firing that every landing
carries: `workflow_run` on the main pipeline (`CI`, `main`, `types: [completed]`). The guard job
runs only when the upstream landing succeeded, and the lane defers — `scripts/ci_images.py publish
agent` looks the content-hash tag up, builds nothing when it is already on GHCR, and still moves
`:latest` onto it (issue #5915). The path-filtered push and the `workflow_dispatch` override stay.

## Verified against the spec

- `pytest tests/test_ci_images.py` — 75 passed (5 new: firing surface, no clock, header parity,
  deferral without a build, guard-before-publish with the conclusion gate).
- `make lint`, `make check-workflows`, `make check-wiring`, `make check-docs` — rc 0.
- `make openspec-validate NAME=agent-image-lane-firing` — rc 0.
- `make check-ci-discipline` rc 2 on this host because the Makefile's `python3` has no `yaml`;
  the identical run at `origin/main` is also rc 2, so it is not introduced by this change (the
  gate runs in the CI container).
