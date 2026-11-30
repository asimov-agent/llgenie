# Spec Delta: bot-fleet-together

## ADDED Requirements

### Requirement: The fleet page names the roster, the cron, and the order

`docs/BOT-FLEET.md` SHALL name the thirteen profiles listed in `agents/manifest.json`, the five planner cron job ids, and the order rebase, then review proof, then approve. `README.md` and `docs/BOTS.md` SHALL link that page.

#### Scenario: a reader can find the page from the README

- **Given** `README.md`
- **When** its document table is read
- **Then** it links `docs/BOT-FLEET.md`

#### Scenario: the page names the approve job and the rebase job

- **Given** `docs/BOT-FLEET.md`
- **When** the cron table is read
- **Then** it contains `db0a3e1a3d7c` and `71c5192ebdba`

### Requirement: Drift and the merge rule are stated

The page SHALL state that a live planner prompt whose length differs from the versioned file is drift reported by `make check-tick-prompt` and `make check-cron-drift`, and SHALL record the 2026-11-30 measurement against `99077b0f`. The page SHALL state that the approve cron merges only a concluded-green clean head as the other identity, and that a rebase push may cancel an in-progress check run.

#### Scenario: the measurement sha is on the page

- **Given** `docs/BOT-FLEET.md`
- **When** the sync section is read
- **Then** it contains `99077b0f` and `check-cron-drift`

#### Scenario: a red head is not described as merged

- **Given** `docs/BOT-FLEET.md`
- **When** the approve section is read
- **Then** it says a red check is deferred and `--admin` is not passed while a check is red
