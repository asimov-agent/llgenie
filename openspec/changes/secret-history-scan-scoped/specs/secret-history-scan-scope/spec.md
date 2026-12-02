# Spec Delta: secret-history-scan-scope

## ADDED Requirements

### Requirement: The history secret scan shall read only the landing chain of the checked-out head

`make secret-scan-history` SHALL invoke the pinned gitleaks image with
`--log-opts "HEAD --first-parent"` so the scan covers the first-parent history of the checked-out
head and never commits reachable only through sibling refs. The repository config, `--redact`,
`--no-banner` and `--exit-code 1` behaviour are unchanged.

#### Scenario: main run scans main's landing chain only

- **Given** a full-history CI checkout of `main` where a never-landed side branch carries a
  credential-shaped literal
- **When** `make secret-scan-history` runs in the lint lane
- **Then** the scan exits 0 and reports no leak, because the literal is not on the landing chain

#### Scenario: an on-chain credential still reds the scan

- **Given** a commit on HEAD's first-parent chain that added a credential value
- **When** `make secret-scan-history` runs
- **Then** the scan exits non-zero and names the finding (redacted)

### Requirement: The self-test shall prove the scope in both directions

`make secret-scan-self-test` SHALL plant a credential on a side branch that is never merged into
HEAD and assert that the scoped (`HEAD --first-parent`) scan reports no leak while the unscoped
scan of the same repository reports one, in addition to the existing on-chain control.

#### Scenario: side-branch credential is out of scope

- **Given** a temporary repository whose HEAD chain is clean and whose side branch carries the
  planted value in a commit
- **When** the self-test runs the scoped history scan
- **Then** it exits 0 (no finding), while the unscoped scan exits non-zero
