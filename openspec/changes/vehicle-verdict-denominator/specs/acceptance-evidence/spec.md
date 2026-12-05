# Spec delta: acceptance-evidence

## ADDED Requirements

### Requirement: The vehicle leg counts only the lanes the verdict judges

The supersession leg that reads a closing pull request's head SHALL count a red check as a vehicle
finding only when that check was posted by a workflow the verdict judges, as recorded in
`data/verdict-roster.json`. Red check-runs posted by a workflow deliberately outside that roster
SHALL still be measured and recorded, demoted and labelled with their workflow, and SHALL NOT make
the sweep red. A red check whose run cannot be attributed to a roster entry SHALL be counted as a
finding, never silently dropped.

#### Scenario: A red lane the verdict does not judge is not a vehicle finding

- **GIVEN** a closed issue whose ticked criterion cites a run that concluded `success`
- **AND** the PR closing that issue has at its head a completed `failure` from a workflow recorded
  `judged: false` in the verdict roster
- **WHEN** `make audit-ticks` runs the vehicle leg
- **THEN** the issue is not in `vehicle_red`
- **AND** the red check appears in `vehicle_unjudged_red` with its workflow name
- **AND** the census prints it as a demoted line, not as a finding

#### Scenario: A red lane the verdict judges is still a finding

- **GIVEN** the same issue and closing PR
- **AND** a completed `failure` posted by a workflow recorded `judged: true`
- **WHEN** the vehicle leg evaluates that head
- **THEN** the issue is in `vehicle_red` and an annotation is rendered for it

#### Scenario: An unattributed red is never dropped

- **GIVEN** a red check-run at a closing PR head whose run cannot be read from the wire
- **WHEN** the vehicle leg evaluates that head
- **THEN** the check is counted as a vehicle finding, because the leg may not assume a red it cannot
  attribute is outside the denominator

#### Scenario: The denominator is pinned hermetically

- **GIVEN** a recorded fake `gh` fixture with one green judged lane and one red unjudged lane
- **WHEN** the audit runs against it
- **THEN** `vehicle_red` is empty and `vehicle_unjudged_red` carries the red lane
