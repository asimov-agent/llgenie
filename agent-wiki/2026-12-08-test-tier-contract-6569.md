---
type: record
status: reviewed
issue: 6569
related: ["[[2026-10-25-engine-build-dispatch]]", "[[2026-10-31-no-skip-guard-one-contract]]", "[[2026-10-21-unit-gate-hermetic]]", "[[2026-10-20-unit-suite-aggregator]]"]
---

# The test tiers: the unit suite stubs the daemon, the engine lane runs the engine for real (issue #6569)

## Verified against the spec

`openspec/changes/test-tier-contract` — capability `test-tier-contract`. The contract, measured on
`origin/main` `2bd3162c3`: `make test-unit` selects **339** modules, `tests/fixtures/unit-suite.json`
defers **19**, and `.github/workflows/engine-build.yml` drives `build-engine` ×3,
`test-engine-stage` ×3, `test-engine-install` ×3 and `test-engine` ×12.

## The root cause, not the symptom

Four product scripts (`scripts/engine_image.py:117`, `scripts/ci_images.py:62`,
`scripts/scanner_image.py:45`, `scripts/security_scan.py:52`) resolve
`RUNTIME = os.environ.get("RUNTIME") or "docker"` and exec it. Six unit modules wrote their own
stand-in for that binary (`tests/test_security_scan.py`'s `DOCKER_STUB_*` script,
`tests/test_engine_dies_with_parent.py`, `tests/test_check_engine_launchers.py`, …). Six stubs and no
gate meant a unit test could quietly reach a real daemon — or a real image build — and nothing in the
hermetic job could tell the difference. `tests/test_health.py:163` and
`tests/test_top_tier_serve.py:203` do exec `docker rm -f`; they are live-tier deferrals, not unit
tests.

## What was decided

1. **One seam.** `scripts/container_stub.py` is the only allowed stand-in:
   `stub_runtime(dir, manifests=…, **verbs)` writes an executable `docker` shim, records every argv
   to a JSONL log, answers `manifest inspect` from a manifest, and a test asserts on `calls(log)`.
2. **AST, not strings.** `scripts/test_tiers.py` reads the call sites (`subprocess.run/call/
   check_output/check_call/Popen` and the `scripts/proc.py` seam) so recipe prose inside an assertion
   never trips the rule — the same shape `scripts/check_task_shape.py` uses for `proc-allow`.
3. **The integration tier is named, not invented.** The four engine-lane targets are the tier; the
   gate proves each is wired, that none appears in `scripts/ci_unit.py`, and that a CLI smoke follows
   its build.
4. **The contract is gated prose.** AGENTS.md carries `## The test tiers…` and both owning profiles'
   SOUL name `make check-test-tiers`; `check-test-tiers` reddens if either disappears.

## Mistakes this lane made, so the next one does not

- **A gate added to `scripts/ci_unit.py` is a change to the roster test's arithmetic.** The lane
  inserted `make check-test-tiers` into `MAKE_SEQUENCE` (79 commands) without adding the matching
  `expected.insert(...)` line and the two `== 79` counts. The full unit battery then failed three
  tests (`test_the_sequence_is_the_base_recipes_51_commands_byte_for_byte`,
  `test_sequence_targets_are_the_gate_roster_the_consumers_read`,
  `test_dry_run_prints_all_planned_commands_and_executes_nothing`) that `lane-preflight` does not
  run. Any lane that adds a CI step must run `pytest tests/test_ci_unit_stage.py` before pushing.
- **A rebased lane must re-render its derived artifacts before preflight** — `make -s
  bots-targets-index`, `make -s fleet-docs-freshness-report`, `make -s wiki-graph`, `make -s
  wiki-index-build` — otherwise `check-wiki-graph` reports tree-vs-artifact drift the lane did not
  introduce.

## Current status

`make check-test-tiers` → `[test-tiers] OK every unit daemon exec is stubbed and every integration
target is wired`. 18 new tests: `tests/test_test_tiers.py` (one per spec scenario plus the census)
and `tests/test_container_stub.py` (the shim, run for real). The consolidation of the six hand-written
stubs into the seam is deferred to issue #6568.
