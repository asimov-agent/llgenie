# Spec delta: security-issue-tracker

## ADDED Requirements

### Requirement: the reconciliation read sees the whole board

`scripts/security_issues.py` MUST read the open security board page by page (100 rows per page, continuing until a page returns fewer than 100 rows) rather than a single newest-first page, and the closed scan-evidence read MUST do the same. A finding whose issue is beyond the newest page MUST be updated, not re-created.

#### Scenario: an existing finding beyond the first page

- **Given** a tracker with more than 100 open security issues and a finding whose marker lives on the last page
- **When** `make security-issues` runs against it
- **Then** the finding is counted as an update and no duplicate issue is created

#### Scenario: the closed reconcile read is not capped

- **Given** more than 200 closed security issues with a scan-evidence acceptance box
- **When** `_closed_scan_evidence` runs
- **Then** every page is read, not only the newest 200

### Requirement: one marker key owns one issue

When the same marker key appears on more than one open issue, the tracker MUST keep the lowest-numbered issue as canonical and close each extra issue with a comment that names the canonical issue number and the run that collapsed it. The gate `make check-security-issues` MUST fail if the board read is a single newest-first page again.

#### Scenario: a duplicate filing is collapsed

- **Given** two open issues carrying the marker `trivy:CVE-1:numpy`, numbered 120 and 900
- **When** the reconciliation runs
- **Then** #120 stays open, #900 is closed, and the closing comment names #120

### Requirement: a clear names the scan that cleared it

A finding that is no longer reported MUST be closed with a comment that names both the run URL and the measured sha (`No longer reported by the latest scan (<run_url>) at <sha>`), and `make security-issues` MUST accept `SHA=<head sha>` so the run can supply it.

#### Scenario: the clearing comment carries the proof

- **Given** a finding absent from the newest reports and a run URL with a sha
- **When** the clear loop closes its issue
- **Then** the comment contains the run URL and the sha
