---
type: record
date: 2026-12-09
issue: 6544
status: reviewed
---

# A bump moves a release-URL wheel's pin-exception record with it (issue #6544)

## What was verified against the spec

`openspec/changes/bump-pin-exception/specs/engine-bump/spec.md` requires the bump commit to update
the declaration of every release-URL wheel line it changes. Three scenarios (moved URL, new URL,
idempotent) are mirrored in `tests/test_engine_pins_declare.py`; the committed tree is a no-op.

## Key decision

The rewrite keeps the old record's owner and reason and only replaces the line, so a reviewer's
edited reason survives a bump. `engine_bump.bump` calls it last, after the final generation gate,
so the declaration lands in the same commit as the params the unit gate reads.

## Current status

Implemented on `feat/bump-pin-exception-6544`.
