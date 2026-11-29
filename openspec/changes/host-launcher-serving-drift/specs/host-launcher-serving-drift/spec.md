# Spec Delta: host-launcher-serving-drift

## ADDED Requirements

### Requirement: a host gate shall name launcher serving drift as old tag to committed tag

The repository SHALL provide a make-reachable host gate `check-engine-serving-drift` that compares
the launchers actually installed in `~/bin` with the tags `install_engine_launchers.install_plan()`
computes for this host's backend. For every launcher that carries a different tag, the gate SHALL
print, on stdout, a line naming the engine, the exact old tag and the exact expected tag, so the
drift is reportable rather than silently inherited. A launcher with no `IMAGE=` default SHALL be
named as drift with an empty old tag. The gate SHALL also check that each expected tag resolves in
the registry and SHALL fail on an unpublished tag.

#### Scenario: a host launcher names an older engine tag

- **Given** a bin dir whose `<engine>` launcher carries `<old-tag>` while the committed params
  compute `<new-tag>`
- **When** the host gate runs
- **Then** it prints `SERVING DRIFT <engine> <old-tag> -> <new-tag>` to stdout
- **And** it exits non-zero

#### Scenario: sabotage then restore flips the verdict

- **Given** a green host whose `<engine>` launcher carries the committed `<new-tag>` and whose
  original bytes were copied aside first
- **When** that one launcher's `IMAGE=` default is changed back to `<old-tag>` and the host gate runs
- **Then** the gate prints `SERVING DRIFT <engine> <old-tag> -> <new-tag>` and exits non-zero
- **When** the original bytes are restored and the host gate runs again
- **Then** it prints `0 stale` and exits zero, proving the verdict tracks the launcher

#### Scenario: a host launcher is current

- **Given** every installed launcher carries the tag the writer computes
- **When** the host gate runs
- **Then** it prints a clean verdict containing `0 stale`
- **And** it exits zero when every expected tag also resolves

#### Scenario: a committed tag is not published

- **Given** a launcher whose tag is current but whose expected tag resolves no registry manifest
- **When** the host gate runs
- **Then** it names the tag as `NOT PUBLISHED` and exits non-zero

### Requirement: the host gate shall not be a CI gate

The host gate SHALL be a make target that is not invoked by the `ci-unit` sequence. A runner with
no launchers is not evidence of a healthy host: the host gate's verdict is only meaningful on a
machine that has installed launchers.

#### Scenario: CI has no host launchers

- **Given** the `ci-unit` make sequence used by the pipeline
- **When** the sequence is inspected
- **Then** `check-engine-serving-drift` is absent from it
- **And** the existing `check-engine-launchers` CI gate remains in it

### Requirement: the drift gate shall reuse the single tag formula

The drift gate SHALL obtain expected tags from `install_engine_launchers.install_plan()`, the same
function the launcher writer uses. It SHALL NOT reimplement the `<pin>-<params-hash>-<variant>`
formula.

#### Scenario: committed params change

- **Given** a change to an engine's params or pin that changes its computed tag
- **When** the drift gate runs on an unrefreshed host
- **Then** it names that engine's old launcher tag and the new computed tag
- **And** refreshing with `make engine-launchers` makes the gate green without editing the gate
