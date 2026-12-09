## Why

The repository runs two fundamentally different test bodies and says nowhere which is which.
`make test-unit` (339 modules, discovered by `scripts/unit_tests.py` against
`tests/fixtures/unit-suite.json`) runs in `llgenie/test` - a python:3.11-slim container with no GPU
and no built engine image - while the engine lanes build an engine image and run its real binary.
Both resolve the same runtime: four scripts (`scripts/engine_image.py:117`, `scripts/ci_images.py:62`,
`scripts/scanner_image.py:45`, `scripts/security_scan.py:52`) do
`RUNTIME = os.environ.get("RUNTIME") or "docker"` and exec it. Six unit modules hand-wrote their own
stand-in for that binary and two live-tier modules exec the real daemon. Nothing in the tree can tell
a stubbed launch from a real one, so a unit test that reaches a daemon it cannot reach either reddens
for the wrong reason or passes vacuously.

Issue #6569, measured on `origin/main` 2bd3162c3.

## What Changes

- **A single stub seam** `scripts/container_stub.py`: `stub_runtime(dir, manifests=..., **verbs)`
  writes an executable `docker` shim to a temp dir, records every argv it receives to a JSONL log,
  and answers manifest lookups from the manifest the test supplies. The product code path is
  untouched - it still resolves `RUNTIME` and execs it; only the tier decides what the name points
  at.
- **A tier gate** `scripts/test_tiers.py` with `check` (exit 1 + findings) and `report` (census).
  It reads the AST of every unit-tier module and asks what it EXECUTES - `subprocess.run/call/
  check_output/check_call/Popen` or the `scripts/proc.py` seam - not what a literal mentions.
- **The integration tier is named and pinned**: `build-engine`, `test-engine-stage`,
  `test-engine-install`, `test-engine` must be driven by `.github/workflows/engine-build.yml`, every
  CLI smoke must follow its `make build-engine` in the lane, and no engine build/serve/test target
  may appear in `scripts/ci_unit.py`.
- **Live-tier deferrals are checked**: every module excluded from the unit roster must name a make
  target that exists, so a deferred check is deferred and not dropped.
- **The contract is documented where the agents read it**: a `## The test tiers` section in AGENTS.md
  and `make check-test-tiers` in the SOUL of `llgenie-tester` and `llgenie-ci-pipelines-maintainer`.
  The gate fails RED if either is missing.
- Hugging Face reads and downloads stay real in the unit tier; only the container daemon is stubbed.

## Impact

Unit tests become hermetic without becoming fake: the assertions still check argv, env, tag
resolution and CLI parsing, against a shim that records what it was asked to do. Engine builds and
CLI behaviour are proven only where a real engine exists. Out of scope (filed as #6568): migrating
the six existing hand-written stubs onto the new seam.
