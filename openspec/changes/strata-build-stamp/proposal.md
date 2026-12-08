# Proposal: the strata cell must prove it stamped its engine

## Why

Issue https://github.com/asimov-agent/llgenie/issues/6230: in run 47591450839 (job
`engine-build-strata-rocm`, head `3154ea3bcb57`) the verify probe's stdout was empty, so
`/opt/llgenie/engines/strata/src/engine/BUILD.json` is not in the produced cell. An
unstamped engine makes `setup.py` recompile Strata on every container start — the exact
behaviour the portable build exists to prevent — and it turns the cell's red into a
parsing error nobody can read. Issue
https://github.com/asimov-agent/llgenie/issues/6231 made the probe *name* the missing
stamp (merged in PR #6232); that reports the failure. This change makes the build refuse
to publish a cell that never stamped its engine.

## What changes

- Each strata variant in `skills/engines/strata/SKILL.md` ends its install list with a
  step that asserts `engine/BUILD.json` exists and prints it. The install list is what the
  image build runs, so a missing stamp fails the build instead of shipping a cell that
  recompiles at every start.
- `make check-strata-build-stamp` gates it hermetically: every strata variant's install
  steps must (a) write the stamp, (b) verify it at the same path the verify stage and the
  `binary` field read, and (c) keep the emit and the verify in the same variant.
- `make strata-stamp-report` prints the same findings without failing.

## Scope

Not covered: the upstream `setup.py` reuse check itself (the CI probe in
`tests/test_engine_version.py` still owns that) and any other engine's stamp.
