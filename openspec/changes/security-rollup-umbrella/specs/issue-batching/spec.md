## MODIFIED Requirements

### Requirement: The security no-fix rollup files one umbrella, not one issue per scan

The security leg shall key its rollup on a class marker and record each scan as a dated row inside
that umbrella, so repeated scans of the same condition never open a new issue.

#### Scenario: a scan opens the umbrella once

- **Given** no open issue carrying the class marker `<!-- security-nofix-rollup -->`
- **When** a scan finds advisories with no fixed version
- **Then** exactly one issue is created, carrying the class marker and that scan's row

#### Scenario: a later scan adds a row, not an issue

- **Given** an open umbrella carrying the class marker and one scan row
- **When** a scan at a different head sha finds no-fix advisories
- **Then** no new issue is created and the umbrella body gains a row carrying `<!-- security-nofix-rollup: <sha> -->`

#### Scenario: the same scan runs twice

- **Given** an umbrella whose body already carries the marker for that scan's sha
- **When** the leg runs again with the same sha
- **Then** the umbrella body is unchanged

#### Scenario: the leg is no longer per-scan debt

- **Given** the producer survey runs on this branch
- **When** `make check-issue-producer-survey` runs
- **Then** `scripts/security_issues.py` is not listed as debt in `data/issue-producer-baseline.json`
