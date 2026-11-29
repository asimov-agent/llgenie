# Spec delta — agent-issue-2832-msgpack-guard

## ADDED Requirements

### Requirement: Agent image build patches pip's vendored msgpack

The agent image Dockerfile (`containers/agent/Dockerfile`) SHALL upgrade `pip` to a version whose `pip._vendor.msgpack` is at least 1.2.1 in every Python interpreter it ships: the Hermes tools Python under `${HERMES_HOME}/tools`, the uv-managed CPython installs under `${HOME}/.local/share/uv/python`, and `/usr/local/bin/python3`. The build SHALL assert the patched vendored version inline for each interpreter and SHALL fail if it is below 1.2.1. GHSA-6v7p-g79w-8964 SHALL be named in the step so the reason survives future rebuilds.

#### Scenario: a bundled interpreter still vendors a vulnerable msgpack

- **WHEN** the shipped inline assertion runs against a `pip._vendor.msgpack` reporting `1.1.2`
- **THEN** it exits non-zero with the interpreter path and version in the error

#### Scenario: every bundled interpreter vendors a patched msgpack

- **WHEN** the shipped inline assertion runs against `pip._vendor.msgpack` reporting `1.2.1` or `1.2.4`
- **THEN** it exits zero

### Requirement: Agent image build refuses a leftover vulnerable msgpack artifact

The same Dockerfile SHALL run a build-time guard after the install chain and before the final non-root `USER`. The guard SHALL search every configured root for a `msgpack` artifact whose version is 1.1.2 (including uv wheel-cache files named `1.1.2-…` under a `msgpack` path and `msgpack-1.1.2*` distribution metadata) and SHALL fail the build with a message naming GHSA-6v7p-g79w-8964 when any such artifact is found. The roots SHALL be configurable through `ARG MSGPACK_GUARD_ROOTS` so the shipped snippet can be exercised against a hermetic fixture tree.

#### Scenario: a vulnerable artifact blocks the build

- **WHEN** the shipped guard runs with a root containing `…/pypi/msgpack/1.1.2-abc.msgpack`
- **THEN** it exits non-zero and its stderr names GHSA-6v7p-g79w-8964 and the offending path

#### Scenario: a patched artifact passes the build

- **WHEN** the shipped guard runs with the same root containing only `…/pypi/msgpack/1.2.3-abc.msgpack`
- **THEN** it exits zero and reports that no msgpack 1.1.2 is present

### Requirement: Both build steps are pinned by behavioural regression tests

`tests/test_agent_image_refresh.py` SHALL read each shipped `RUN` snippet out of the real `containers/agent/Dockerfile` and execute it: the cache guard against a temporary root, and the vendored-version assertion against a fabricated `pip._vendor.msgpack` module. Asserting only that advisory text appears in the file SHALL NOT be sufficient.

#### Scenario: unit battery guards the shipped snippets

- **WHEN** `pytest tests/test_agent_image_refresh.py -q` runs
- **THEN** both new tests pass against the committed Dockerfile and would fail if either build step were removed or weakened
