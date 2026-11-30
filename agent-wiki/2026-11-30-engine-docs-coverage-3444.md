# 2026-11-30 — engine docs coverage (#3444)

Measured at canonical `origin/main = b8780ff17141dad8edc54a399ad1e833801ca7d8`
(`AGENTS.md`: 1602 lines / 109563 bytes / sha256 `24a4d602809cd829fac8c214f963ed95b79754e09cf3f53a200ae8d6c0a48280`).
Implements issue #3444 (one branch, one PR).

## What changed

- `docs/ENGINES.md`: added `edge0` (`yes`, `cuda`, multi-file pack directory + CUDA 13 build) and
  `Surogate` (`yes`, `cuda`, published cu130 wheel with GGUF + safetensors) to the
  "Engine | Servable | Backends" table; removed the stale `all 16 skills` count from the
  `make engine-list` line; documented `make check-engine-docs` and `make engine-docs-report`.
- `scripts/check_engine_capabilities.py`: added `check-docs` / `report-docs`. E6 parses the real
  docs table, resolves display names through the mapper's own `reg_name` (plus two explicit
  aliases for MLX/LiteRT qualifiers), and reports every mapper engine with no docs row.
  The verdict is a SUBSET (`mapper ⊆ docs`): an extra docs row is fine, never an equality.
- `mk/engines.mk` / `Makefile`: `.PHONY` targets `check-engine-docs` / `engine-docs-report`;
  `scripts/ci_unit.py::MAKE_SEQUENCE` runs `make check-engine-docs` after
  `make check-engine-capabilities` (so `ci-unit` carries the gate). `scripts/issue_bot_gates.py`
  classifies it as DEFERRED with a reason, matching the other static ci-unit reads.
- `tests/test_engine_docs_coverage.py` and `tests/test_ci_unit_stage.py` lock the subset verdict,
  the two rows' values, the CI/macros wiring and the CLI exit code.

## Verification

Before the rows, at `b8780ff17`: `python3 scripts/check_engine_capabilities.py report-docs` printed
`mapper engines=18 docs engines=16 missing=edge0, surogate`; `check-docs` rc=1.
After the rows: `make check-engine-docs` rc=0
(`every mapper engine (18) has a docs row; docs names 18 engines (subset, extras are fine)`),
`make check-engine-capabilities` rc=0, `make check-docs` rc=0, `make check-wiring` rc=0,
`make issue-bot-gates-check` rc=0.

Sabotage control on the real file: hid the `Surogate` row → `make check-engine-docs` rc=1
with `E6 mapper engine 'surogate' has no row ...`; restored from a byte copy → rc=0, and
sha256 before/after both `2a7d8c390705e05c61e1221443174a1ab56cf7ec974a20fb3194b05d0a9a066f`
(IDENTICAL). The gate therefore tracks the docs row itself, not a fixture or a test-side verdict.

Decision: no engine pin, skill, params file, Dockerfile, image or workflow is touched. The gate
is a subset check as #3444 requires; a docs row naming an engine outside the mapper is not a
finding, so the next legitimate addition does not force an equality edit.
