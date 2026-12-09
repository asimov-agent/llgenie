## ADDED Requirements

### Requirement: The unit battery is tiered by what the lane can control

`make ci-unit` SHALL classify every gate in its roster as PR-local or ambient, and a pull-request lane SHALL run the PR-local gates plus only the ambient gates whose derived scope intersects the lane's changed files. The main lane SHALL run the full roster.

#### Scenario: every gate in the roster is classified

- **Given** the `ci-unit` roster read from `scripts/ci_unit.py`
- **When** `make check-gate-tiers` runs
- **Then** each gate is reported as PR-local or ambient, and the command exits 0 with the census printed

#### Scenario: an unclassified gate is a finding

- **Given** a gate added to the `ci-unit` roster that is in neither tier
- **When** `make check-gate-tiers` runs
- **Then** it exits non-zero and names the gate

#### Scenario: a stale ambient entry is a finding

- **Given** an ambient gate listed in the classification that no longer appears in the roster
- **When** `make check-gate-tiers` runs
- **Then** it exits non-zero and names the stale entry

### Requirement: Ambient gates run where the drift happens

`make main-freshness` SHALL run the ambient set as a standalone target, and the main pipeline SHALL keep the unfiltered roster so that every merge to main re-checks the whole corpus.

#### Scenario: the main lane keeps the full battery

- **Given** a push to `main`
- **When** the unit lane runs `make ci-unit`
- **Then** the tier is not restricted and all 80 gates are attempted

#### Scenario: a lane touches a denominator, so its gate runs

- **Given** a pull request whose diff changes `tests/fixtures/trend-list-matrix.json`
- **When** `make ci-unit GATE_TIER=pr` runs in that lane
- **Then** `make check-trend-list-matrix` is in the executed sequence

#### Scenario: a lane that touches nothing related skips the ambient gate

- **Given** a pull request whose diff changes only `tests/test_wiki_lookup.py`
- **When** `make ci-unit GATE_TIER=pr` runs in that lane
- **Then** `make check-trend-list-matrix` is not in the executed sequence, and the PR-local gates still run

### Requirement: Acceptance proofs re-seat themselves at the live head

`make reseat-proofs PR=<n>` SHALL re-measure every `(proven: <command> rc=<n> <sha>)` token in a pull request body and its linked issue bodies at the live head, rewrite the measured values, and exit non-zero when a measured rc differs from the claimed rc.

#### Scenario: a stale proof is rewritten

- **Given** a PR body whose proven token names a sha that is no longer the head
- **When** `make reseat-proofs PR=<n>` runs
- **Then** the token's sha is replaced by the live head after the command is re-run, and the target exits 0

#### Scenario: a broken proof is not papered over

- **Given** a proven token claiming `rc=0`
- **When** re-running that command at the head returns a non-zero rc
- **Then** `reseat-proofs` exits non-zero and names the command and both rc values
