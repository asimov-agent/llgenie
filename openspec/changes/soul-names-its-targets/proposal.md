# Proposal: the owning SOUL names the gates its lane runs

## Why

A profile acts from its `SOUL.md`. Measured at the lane head, three gates exist in the Makefile with no
owning profile instructed to run them (issues #6221, #6226, #6229):

- `make wiki-index-build`, `make wiki-index-report`, `make wiki-log-append`, `make check-wiki-index`
  (from issue #6194) appear in `docs/BOTS.md` and a skill reference but not in
  `agents/llgenie-documentation-maintainer/SOUL.md`, and `agent-wiki/log.md` is unnamed in
  `agents/llgenie-status-keeper/SOUL.md`, which reads that log.
- `make agent-image-installer-sha` (from issue #6225) is wired into `publish-agent-image.yml` and the
  README, but `agents/llgenie-ci-pipelines-maintainer/SOUL.md` never names it.
- `make agents-budget-report` / `make check-agents-budget` (issue #6205) measure the instruction corpus,
  and the lane that owns the rulebook did not state the ratchet it is subject to.

A target that exists only in a reference file and a doc table is a target the lane will not run: the
index rots until the gate reddens a pipeline hours later.

## What Changes

- Each lane's SOUL gains the bullet naming its targets, placed in the lane's own section so the canonical
  fleet fence stays byte-identical to `agents/standing-rules.md`.
- Every added line is offset by compressing duplicated prose in the same file, because
  `make check-agents-budget` is a shrink-only ratchet: the corpus may not grow.

## Not covered

- Nothing else: the gates themselves shipped with issues https://github.com/asimov-agent/llgenie/issues/6194,
  https://github.com/asimov-agent/llgenie/issues/6225 and https://github.com/asimov-agent/llgenie/issues/6205,
  all merged.
