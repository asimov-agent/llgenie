# Strata engine build stamp

## ADDED Requirements

### Requirement: Every strata variant stamps the engine it compiles, and checks the stamp in the same cell
The strata install steps that compile the engine MUST write `engine/BUILD.json` inside the engine
source directory and MUST verify that exact file after the compile that writes it (issue #6230).

#### Scenario: a variant whose install list ends without the stamp check fails the gate
- **Given** a strata variant in `containers/engines/params/strata.json` whose install steps compile the engine but contain no `test -f engine/BUILD.json` step
- **When** `make check-strata-build-stamp` runs
- **Then** the gate exits non-zero and names the variant and the missing verify step

#### Scenario: a variant that stamps and verifies passes
- **Given** a strata variant whose install steps write `engine/BUILD.json` and then verify that exact path
- **When** `make check-strata-build-stamp` runs on the committed tree
- **Then** the gate exits zero and reports the stamp path per variant

#### Scenario: verifying before the compile that writes the stamp is a finding
- **Given** a strata variant whose stamp check step comes before the compile step that writes the stamp
- **When** `make check-strata-build-stamp` runs
- **Then** the gate exits non-zero and names `verify-before-compile` for that variant

### Requirement: The stamp path matches the binary the cell advertises
The gate MUST compare the stamp's directory with the directory of the binary the engine skill
declares, and report a mismatch as a finding.

#### Scenario: the stamp lives where the binary is not
- **Given** a strata variant whose `binary` field is `{src}/dist/strata` while its stamp is written to `engine/BUILD.json`
- **When** `make check-strata-build-stamp` runs
- **Then** the gate exits non-zero with a `stamp-path-mismatch` finding naming both paths

### Requirement: The variant's Dockerfile must run the install steps
A strata variant is only stamped if the Dockerfile for that backend runs
`engine_runner.py install`; the gate MUST report a Dockerfile that does not.

#### Scenario: the install never runs
- **Given** a strata backend whose Dockerfile contains no `engine_runner.py install` line
- **When** `make check-strata-build-stamp` runs
- **Then** the gate exits non-zero with an `install-not-run` finding

### Requirement: A report never blocks a merge
`make strata-stamp-report` MUST print the census and exit zero whatever the findings are.

#### Scenario: the report on a broken variant
- **Given** a strata variant that never checks its stamp
- **When** `make strata-stamp-report` runs
- **Then** it prints the finding and exits 0
