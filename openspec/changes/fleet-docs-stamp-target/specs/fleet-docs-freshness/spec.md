## ADDED Requirements

### Requirement: The fleet census gate ships a stamp verb

The fleet-census gate SHALL expose a `stamp` command that rewrites every fleet document's measurement line and machine-readable claim block from the tree it is run against, so a red `check` has a repair inside the repository rather than a hand edit.

#### Scenario: A stale census is repaired by the stamp

- **Given** a fixture tree whose fleet documents assert `make-targets=4` while the make roster projects 7 targets
- **When** `python3 scripts/fleet_docs_freshness.py stamp --root <fixture>` is run
- **Then** each fleet document's `Measured <date> against <ref> <sha>` line names the stamping commit
- **And** each `<!-- fleet-measure: ... -->` block asserts the census the tree derives
- **And** the command exits 0

#### Scenario: Stamping is idempotent

- **Given** a fleet document already stamped against the current tree
- **When** `stamp` is run a second time
- **Then** the document is byte-identical to its stamped form
- **And** the command exits 0

#### Scenario: The gate stays the referee

- **Given** a fleet document whose asserted count does not match the tree
- **When** `check` is run
- **Then** the finding names the repairing target `make fleet-docs-stamp`
- **And** the command exits 1

#### Scenario: The target is wired

- **Given** the Makefile contract that every script is reachable from a target CI runs
- **When** `make check-wiring` projects the roster
- **Then** `fleet-docs-stamp` is a declared target that invokes `scripts/fleet_docs_freshness.py stamp`

### Requirement: The SOP gate reads the stamp the freshness gate writes

The fleet SOP gate SHALL accept a measurement line that names a ref before its sha — `origin/main`,
`HEAD`, or a lane branch — so the line one fleet gate writes is always readable by the gate that
inspects it. A line that names no sha remains a refusal.

#### Scenario: A stamp naming the head it was measured on is a measurement

- **Given** a fleet document stamped ``Measured 2026-12-07 against `HEAD` `7095ba8152080aedb264117c501a9002e9e35bbb```
- **When** `make check-fleet-sop` runs
- **Then** the gate reads the sha and reports no `measured` finding
- **And** the command exits 0

#### Scenario: A line naming a ref but no sha is still an assertion

- **Given** a fleet document whose line is ``Measured 2026-12-07 against `HEAD``` with no sha
- **When** `make check-fleet-sop` runs
- **Then** the gate names the missing measured reference
- **And** the command exits non-zero
