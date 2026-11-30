## ADDED Requirements

### Requirement: No-fixed-version advisories are tracked, never promised a bot fix

The security issue issuer SHALL file every advisory whose severity is in `issue_severities`,
including advisories with no `FixedVersion`. A no-fix finding SHALL carry the `no-fix-available`
label and SHALL NOT carry `auto-fixable`. `require_fix` SHALL continue to govern bump floors in
`security_bumps.py` only; it SHALL NOT suppress an advisory from the tracker. On reconciliation,
`auto-fixable` SHALL be removed from an issue whose finding no longer names a fixed version, and
`no-fix-available` SHALL be removed when a fix becomes available. (`security-issues`, issue #3319)

#### Scenario: A no-fix HIGH advisory survives the require_fix policy

- **GIVEN** a trivy report with a HIGH advisory that has no `FixedVersion` and the unchanged
  `require_fix=true` policy
- **WHEN** `issue_findings()` selects findings for the tracker
- **THEN** the advisory is present with `no-fix-available` and without `auto-fixable`, and
  `make security-bumps-plan` still derives no floor from it

#### Scenario: A stale fix promise is reconciled

- **GIVEN** an open finding issue that still carries `auto-fixable` after its advisory lost the
  fixed version
- **WHEN** the issuer reconciles that issue's labels
- **THEN** `auto-fixable` is removed and `no-fix-available` is present on read-back

### Requirement: The no-fix rollup names the owner of each historical advisory

The issuer SHALL provide a `rollup-nofix` command that creates or updates ONE SHA-named issue
carrying the marker `<!-- security-nofix-rollup: <sha> -->`, listing every no-fix advisory in the
named report with its package, image ref@digest and the owner file resolved from
`containers/scanned-images.json`. The command SHALL be idempotent and SHALL NOT close or clear any
other issue. (`security-issues`, issue #3319)

#### Scenario: Every no-fix advisory is visible with an owning file

- **GIVEN** a report with two no-fix advisories and one advisory naming a fixed version
- **WHEN** the rollup body is rendered
- **THEN** both no-fix advisories appear with image and owner file, the fixed-version advisory
  does not, and the run id and measured sha are named
