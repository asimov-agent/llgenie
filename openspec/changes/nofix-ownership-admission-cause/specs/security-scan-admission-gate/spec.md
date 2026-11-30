## ADDED Requirements

### Requirement: An aborted image scan defers the red, never skips the verdict

The daily security scan workflow SHALL capture the outcome of `make security-scan-images` with
`id: images` and `continue-on-error: true`, so that a failing scan step cannot skip the coverage,
issue, upload and verdict steps. Its LAST step SHALL run on `steps.images.outcome == 'failure'`
and SHALL distinguish `finding-red` (the policy gated a finding) from `scan-step-failed` (a scan
step aborted), naming the GitHub run id and job id in the error line. The LAST step SHALL remain
the only place the run's exit code is raised. (`security-scan`, issues #3319, #2967)

#### Scenario: The images step aborts on a missing registry index

- **GIVEN** a daily run whose `make security-scan-images` step fails on the syft pin
- **WHEN** the job executes
- **THEN** coverage, issue filing and verdict still run, the LAST step is the sole red, and its
  error names `scan-step-failed` with the run/job id and explicitly not `finding-red`

#### Scenario: A normal gated finding still prints finding-red

- **GIVEN** all scan steps succeed and the policy gates a finding
- **WHEN** the LAST step raises
- **THEN** it prints `finding-red`, names the filed issues and the regenerated bump PR, and keeps
  `pr_fail_on=[]` / `enforce_events=[schedule, workflow_dispatch]` unchanged (#738)
