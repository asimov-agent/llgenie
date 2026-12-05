# Spec delta: engine-pin-publishing

## ADDED Requirements

### Requirement: The publish-age probe uses the clock its caller injects

The committed-sweep probe SHALL measure a published cell's age with the clock passed to
`check_committed` (`age_clock`), never with the runner's wall clock, whenever a clock is
supplied. A fixture-pinned age assertion SHALL therefore hold on every day the battery
runs.

#### Scenario: Injected clock drives the reported age

- **Given** a fixture whose published tag reports `created_at` `2026-11-25T00:00:00Z`
- **When** `check_committed` is called with `age_clock` frozen at `2026-12-04T00:00:00Z`
- **Then** the summary names `oldest 9d` regardless of the runner's real date

#### Scenario: A different clock yields a different age

- **Given** the same fixture published date `2026-11-25T00:00:00Z`
- **When** the same sweep is run with `age_clock` frozen at `2026-12-10T00:00:00Z`
- **Then** the summary names `oldest 15d`, proving the age came from the injected clock
  and not from wall-clock `now`
