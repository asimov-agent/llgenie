# The owning SOUL names the targets its lane runs (issues #6221, #6226, #6229)

**Issues:** [#6221](https://github.com/asimov-agent/llgenie/issues/6221), [#6226](https://github.com/asimov-agent/llgenie/issues/6226), [#6229](https://github.com/asimov-agent/llgenie/issues/6229)
**Gate:** `make check-agent-skills`, `make check-agent-profiles-ratchet`
**Test:** `tests/test_agent_profiles.py`

## What was measured

Three gates existed in the Makefile with no owning profile instructed to run them:

- `make wiki-index-build`, `make wiki-index-report`, `make wiki-log-append`, `make check-wiki-index`
  (issue #6194) appear in `docs/BOTS.md` and a skill reference, but not in
  `agents/llgenie-documentation-maintainer/SOUL.md`, and `agent-wiki/log.md` was unnamed in
  `agents/llgenie-status-keeper/SOUL.md`.
- `make agent-image-installer-sha` (issue #6225) is wired into `publish-agent-image.yml` and README,
  but `agents/llgenie-ci-pipelines-maintainer/SOUL.md` never mentions it.
- `make agents-budget-report` / `make check-agents-budget` (issue #6205) measure the corpus against the
  20,000-byte / 40-line / 100,000-character caps, and the lane that owns the rulebook did not name them.

## What was decided

Each bullet lands in the lane's own section, outside the canonical fleet fence, so
`make check-agent-profiles` keeps the fence byte-identical to `agents/standing-rules.md`. A profile is
not allowed to act on a target it does not state.

See also [[2026-12-06-fleet-map-gate.md]] for how the lane map is derived.
