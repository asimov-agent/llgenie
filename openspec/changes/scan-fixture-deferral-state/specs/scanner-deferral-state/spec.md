# Scanner deferral state

## ADDED Requirements

### Requirement: The scanner-deferral record is the run's, not a step's

`scripts/security_scan.py` resolves its deferral record from the run state directory
(`SCANNER_STATE_DIR`, defaulting to the repository's `security-reports/`), never from the report
directory of the step that is running. A step that sends its reports elsewhere still honours the
deferrals an earlier step recorded (issue #5893).

#### Scenario: a step with its own report directory still sees the deferral

Given an earlier step recorded a syft deferral in the lane's state file and the daemon holds the
image it built,
when a later step runs with `SECURITY_REPORTS` pointing at `security-reports-fixture/`,
then resolving that ref takes the deferral path and the fixture directory holds no record of its own.

#### Scenario: a record that is not where the run keeps it fails loudly

Given the daemon holds an image this run built and the state file the scan reads is empty,
when the scan resolves that ref,
then it asks the registry and — finding no index for an unpublished deferral — exits with "the
registry cannot answer" naming the ref.

#### Scenario: the fixture recipe names the shared state

Given `make security-scan-fixture` runs,
when its recipe is read,
then it names both `SECURITY_REPORTS` for its own reports and `SCANNER_STATE_DIR` for the run's
record.
