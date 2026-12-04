# Tasks

- [x] Create the OpenSpec change (proposal + spec delta + this checklist) before code
- [x] Derive the daily image-scan targets from the published census: `uncovered_published_targets`
  in `scripts/security_scan.py`, additive to the allow-list (`make security-scan-images`)
- [x] Record engine/variant in the scan meta so a lane-run scan counts as coverage evidence
- [x] Tests: uncovered cell becomes a target, covered cell is not rescanned, an unpublished ref
  fails the walk, a lane-run meta without a digest is refused (`pytest tests/test_security_scan.py`
  → 107 passed)
- [x] Docs trio: dated `agent-wiki/` note + `docs/changes.d/` row + `make changes-index`, and
  `make check-docs` green
- [x] Mirror the fix into issue #5867's body so issue, spec and code agree
- [x] Gates run on this tree: `make lint`, `make openspec-validate NAME=published-cell-scan-targets`,
  `make check-docs`, `make lane-preflight`
