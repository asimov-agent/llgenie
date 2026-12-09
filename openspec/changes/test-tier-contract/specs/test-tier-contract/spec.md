# Spec Delta: test-tier-contract

## ADDED Requirements

### Requirement: The unit tier shall never exec a real container daemon

Every module selected by `scripts/unit_tests.py` (discovery from `tests/test_*.py` minus
`tests/fixtures/unit-suite.json`) SHALL be checked by `scripts/test_tiers.py` at the AST level: an
executed command (`subprocess.run`, `subprocess.call`, `subprocess.check_output`,
`subprocess.check_call`, `subprocess.Popen`, or the `scripts/proc.py` seam `run_live`/`run_ok`/
`run_text`/`run_checked`) whose first argv element is `docker`, `nerdctl`, `podman` or the `RUNTIME`
variable is a finding `unit-daemon-exec-unstubbed` UNLESS the module names the stub seam
(`scripts/container_stub.py`, `stub_runtime`, `DOCKER_STUB` or `RUNTIME_STUB`). A string literal that
merely mentions a recipe SHALL NOT be a finding.

#### Scenario: a unit module execs the daemon without the seam

- **Given** a unit-tier module that contains `subprocess.run(["docker", "run", "img"])`
- **And** no reference to `scripts/container_stub.py` or a stub marker in that module
- **When** `scripts/test_tiers.py check` runs
- **Then** it exits 1 and reports `unit-daemon-exec-unstubbed` naming the module and line

#### Scenario: prose about a recipe is not an execution

- **Given** a unit-tier module containing the string `"docker run --rm img"` inside an assertion about
  a Makefile recipe
- **When** `scripts/test_tiers.py check` runs
- **Then** no `unit-daemon-exec-unstubbed` finding is reported for it

#### Scenario: the unit tier never builds an engine

- **Given** a unit-tier module that executes `make build-engine` or `docker buildx build`
- **When** `scripts/test_tiers.py check` runs
- **Then** it reports `unit-executes-an-engine-build` for that module

### Requirement: The stub seam shall be the single stand-in for the runtime

`scripts/container_stub.py` SHALL provide `stub_runtime(dir, manifests=None, **verbs)` that writes an
executable `docker` shim, records every argv it receives to a JSONL log, and answers
`manifest inspect` from the manifest, plus `calls(log)` that returns the recorded argv in order.
`scripts/test_tiers.py` SHALL report `stub-seam-missing` when the seam is absent.

#### Scenario: the shim records what it was asked to do

- **Given** a test that calls `stub_runtime(tmp_path, manifests={"trivy": {"tag": "075106faf4ba"}})`
- **And** runs the shim from that directory with `manifest inspect ghcr.io/x/trivy:abc`
- **When** `calls(log)` is read
- **Then** the log contains the argv of every invocation and the digest lookup exits 0 naming the
  manifest tag

#### Scenario: a verb can be made to fail on purpose

- **Given** `stub_runtime(tmp_path, build="0")`
- **When** the shim is invoked with `build`
- **Then** it exits non-zero, so a test can prove its code handles a failed build

### Requirement: The integration tier shall be named, wired, and kept out of the unit job

`scripts/test_tiers.py` SHALL define the integration targets `build-engine`, `test-engine-stage`,
`test-engine-install` and `test-engine`. Each SHALL appear in
`.github/workflows/engine-build.yml`, else `integration-target-unwired` is reported. Every
`make test-engine`, `make test-engine-stage` or `make test-published-engine` step SHALL follow a
`make build-engine` step in the same lane, else `integration-smoke-before-its-build` is reported. No
integration target, and no engine build/serve/test target, SHALL appear in `scripts/ci_unit.py`, else
`integration-target-in-unit-job` is reported.

#### Scenario: an integration target nothing runs

- **Given** the contract names `test-engine-install`
- **And** `.github/workflows/engine-build.yml` contains no `make test-engine-install`
- **When** `scripts/test_tiers.py check` runs
- **Then** it exits 1 reporting `integration-target-unwired`

#### Scenario: the unit job carries an engine target

- **Given** `scripts/ci_unit.py` contains the step `"make test-engine"`
- **When** `scripts/test_tiers.py check` runs
- **Then** it reports `integration-target-in-unit-job`

#### Scenario: the smoke precedes its build

- **Given** an engine lane whose first `make test-engine` step appears before any `make build-engine`
- **When** `scripts/test_tiers.py check` runs
- **Then** it reports `integration-smoke-before-its-build`

### Requirement: Every live-tier deferral shall name a target that exists

For each module excluded from the unit roster by `tests/fixtures/unit-suite.json`, the `target` field
SHALL be a make target declared in the Makefile or one of the `mk/*.mk` includes; otherwise
`live-target-dangling` is reported.

#### Scenario: a deferral whose target no longer exists

- **Given** a roster entry `{"reason": ..., "issue": ..., "decided": ..., "target": "test-gone"}`
- **And** no Makefile or `mk/*.mk` declares `test-gone`
- **When** `scripts/test_tiers.py check` runs
- **Then** it reports `live-target-dangling` for that module

### Requirement: The tier contract shall be documented where the agents read it

`scripts/test_tiers.py` SHALL report `contract-not-in-agents-md` when AGENTS.md carries no
`## The test tiers` section, and `contract-not-in-profile-soul` when
`agents/llgenie-tester/SOUL.md` or `agents/llgenie-ci-pipelines-maintainer/SOUL.md` does not name
`make check-test-tiers`.

#### Scenario: the rule is written down

- **Given** AGENTS.md with a `## The test tiers` section and both owning profiles' SOUL naming
  `check-test-tiers`
- **When** `scripts/test_tiers.py check` runs on the tree
- **Then** it exits 0

#### Scenario: documentation drift is a red gate

- **Given** AGENTS.md without the `## The test tiers` section
- **When** `scripts/test_tiers.py check` runs
- **Then** it exits 1 reporting `contract-not-in-agents-md`
