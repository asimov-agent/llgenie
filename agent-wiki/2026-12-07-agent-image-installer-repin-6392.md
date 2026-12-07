---
type: tooling
status: reviewed
last-reviewed: 2026-12-07
date: 2026-12-07
issue: 6392
related: ["[[2026-12-06-agent-image-installer-pin-6225]]", "[[2026-11-20-agent-image-install-sha-2958]]", "[[2026-11-13-agent-image-base-pinned-2617]]"]
---

# The agent image's installer pin, re-measured on the day it landed (issue #6392)

## What was verified against the spec

- `make agent-image-installer-sha` (issue #6225) is the detector; it reported the drift on
  `origin/main` `2ef29b02c72c2a3982cc3dc4c0b8a850cacd3d8c`: the Dockerfile pinned
  `8d965a522cc93defb2690c3928591fb0a2a8b85e8ed727efe385cf868a89068a` and
  `https://hermes-agent.nousresearch.com/install.sh` served
  `834210f073bf44b46d7831cb909287a5582de9dcad322c76e8fd7a70339faa39`.
- The pin is written from that measurement in the same commit, so `scripts/ci_images.py
  installer_sha()` returns 0 and the unit test that fetches the installer for real goes green.
- The gate is unchanged: a drifted pin still prints both hashes and exits 1.

## Current status

The stale pin was the reason three lanes (#6386, #6379, #6389) went red on `linux / unit` for a
cause outside their own diffs. A pin that has aged is a board-wide blocker, so the rule the record
keeps is: when the detector reports drift, the lane that lands next re-measures and writes the new
sha in the same commit — it does not carry the old value forward.
