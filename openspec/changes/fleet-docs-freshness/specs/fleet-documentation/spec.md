## ADDED Requirements

### Requirement: Every fleet document states what it measured and when

Every fleet document in `docs/` that asserts a count SHALL carry a `Measured <YYYY-MM-DD> against <sha>` line naming the commit the counts were derived from. The gate reads the four fleet documents (`docs/ARCHITECTURE.md`, `docs/BOT-FLEET.md`, `docs/FLEET-SOP.md`, `docs/BOTS.md`).

#### Scenario: A fleet document carries its measurement line

- **Given** a fleet document in `docs/`
- **When** `make check-fleet-docs-freshness` reads it
- **Then** the document contains a `Measured <date> against <sha>` line and the gate reports no `missing-measurement` finding for it

#### Scenario: The stamp may name the branch before the sha

- **Given** a fleet document that reads `Measured 2026-12-07 against `origin/main` `c800cc4586aa9fc923369b7848c7d637fcbdfa6b``
- **When** the fleet SOP gate looks for the measured reference
- **Then** it reads the sha out of the line and reports no `measured` finding

#### Scenario: A fleet document with no measurement line is a finding

- **Given** a fleet document whose `Measured` line has been deleted
- **When** `make check-fleet-docs-freshness` runs
- **Then** the gate prints a `missing-measurement` finding naming that file and exits 1

### Requirement: Asserted counts are re-derived from the tree

The freshness gate SHALL derive, from the current tree, every count the fleet documents assert: the number of profiles in `agents/manifest.json`, the number of `.github/workflows/*.yml` files, the number of `docs/*.md` files and the number of `agent-wiki/entities/*.md` entity pages. A count asserted in prose MUST be compared against the derived value.

#### Scenario: An asserted count matches the tree

- **Given** a fleet document asserting the profile count that `agents/manifest.json` currently holds
- **When** `make fleet-docs-freshness-report` runs
- **Then** the report prints `match` for that claim and exits 0

#### Scenario: An asserted count no longer matches the tree

- **Given** a fleet document asserting 13 profiles while the manifest carries 12
- **When** `make check-fleet-docs-freshness` runs
- **Then** the gate prints a `stale-count` finding naming the document, the claim and the derived value, and exits 1

### Requirement: The report prints and never blocks; the check blocks

`make fleet-docs-freshness-report` SHALL print the census for every fleet document and exit 0 whatever it finds; `make check-fleet-docs-freshness` SHALL exit 1 on any finding. Both SHALL be driven through the Makefile and run inside the unit battery.

#### Scenario: The report cannot fail a merge

- **Given** a tree whose fleet documents are stale
- **When** `make fleet-docs-freshness-report` runs
- **Then** the census is printed and the exit code is 0

#### Scenario: The freshness gate is in the battery

- **Given** the `ci-unit` target's make sequence
- **When** `make check-wiring` projects the roster
- **Then** `check-fleet-docs-freshness` is a declared, `.PHONY` target that the battery runs

### Requirement: The architecture bot names the fleet documents it refreshes

The architecture bot's prompt SHALL name the fleet documents whose counts the freshness gate measures, so the numbers move with the tree in the same pass rather than at a human's discretion.

#### Scenario: The bot prompt names the fleet docs

- **Given** `scripts/architecture_bot.py`'s brief
- **When** `make check-workflows` and the freshness test read it
- **Then** the prompt names `docs/FLEET-SOP.md` and `docs/BOT-FLEET.md` alongside `docs/ARCHITECTURE.md`
