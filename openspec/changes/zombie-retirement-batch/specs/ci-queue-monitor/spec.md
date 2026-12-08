## ADDED Requirements

### Requirement: Retirement records are batched into one issue

The zero-job monitor SHALL record every confirmed-concluded phantom run in a single retirement issue per retirement class, carrying one row per run with the run's `zero-job-zombie-retired: run <id>` marker, instead of filing one issue per run.

#### Scenario: A scan confirms several phantom runs at once

- **Given** a scan classifies three runs as confirmed-concluded (`gh run cancel` answers "Cannot cancel a workflow run that is completed") and no open issue carries the `zero-job-retirement-batch` marker
- **When** the monitor files its retirement records
- **Then** exactly one issue is created
- **And** its body contains the retirement marker for all three run ids

#### Scenario: A later scan finds runs not yet recorded

- **Given** an open retirement batch issue whose body already carries the marker for run 100
- **When** a scan confirms run 200 as concluded
- **Then** the batch issue is updated, not a second issue created
- **And** its body ends up carrying the markers for run 100 and run 200

#### Scenario: A run already recorded is not re-filed

- **Given** the batch issue body carries `<!-- zero-job-zombie-retired: run 100 -->`
- **When** a later scan classifies run 100 as a confirmed-concluded phantom again
- **Then** no issue is created and no issue body changes
- **And** the scan reports run 100 as zombie-retired with zero findings

#### Scenario: Retirement markers remain readable after batching

- **Given** retirement markers live as rows in the batch issue's `## Technical` section
- **When** `zombie_retired_run_ids` reads issues in any state
- **Then** every run id marked in the batch is returned as retired

### Requirement: The retirement batch issue follows the issue-body contract

The batch issue body SHALL be rendered by `scripts/issue_body.py::render` with the six sections in order and the dedupe marker as its first line.

#### Scenario: The batch issue is created

- **Given** the monitor creates a retirement batch issue
- **When** its body is read
- **Then** the first line is `<!-- zero-job-retirement-batch -->`
- **And** `## Problem`, `## Why it matters`, `## How we fix it`, `## Benefit`, `## Acceptance criteria` and `## Technical` appear in that order
