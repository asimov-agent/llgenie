# Spec Delta: security-issue-dedupe

## ADDED Requirements

### Requirement: One open security issue per (advisory, package) across scanners

The security tracker SHALL hold at most one open issue per `(advisory, package)` pair regardless of
which scanner reported it. The board index SHALL group issues by `(advisory, package)` derived from
every `security-finding` marker in an issue body, SHALL treat the lowest-numbered issue carrying
that pair as canonical, and SHALL close every other open issue for the pair with a comment naming
the canonical issue. A merged issue's body SHALL carry the marker of every scanner that reports it,
so neither scanner re-files the pair on a later scan.

#### Scenario: two scanners report the same advisory and package

- **Given** an open issue #100 whose body carries `<!-- security-finding: trivy:CVE-1:numpy -->`
- **And** this scan reports `CVE-1` in `numpy` from both trivy and grype
- **When** `make security-issues` applies the findings
- **Then** no second issue is created for the grype finding
- **And** the updated body of #100 carries both the trivy and the grype marker

#### Scenario: an existing cross-scanner pair collapses on the next scan

- **Given** two open issues for `CVE-1` in `numpy`, #90 (grype marker) and #88 (trivy marker)
- **And** the current scan reports the pair from both scanners
- **When** `make security-issues` applies the findings
- **Then** #88 is updated and its body carries both markers
- **And** #90 is closed with a comment pointing at canonical issue #88

#### Scenario: a merged issue is reopened when either scanner still reports it

- **Given** a CLOSED scan-evidence issue whose body carries markers from two scanners
- **And** the current scan still reports the advisory+package from one of them
- **When** `make security-issues reconcile` runs
- **Then** the issue is reopened rather than given a clearing comment

#### Scenario: the dedupe key excludes the scanner

- **Given** the marker `<!-- security-finding: grype:GHSA-2:openssl -->`
- **When** the board index computes its grouping key
- **Then** the key is `GHSA-2:openssl` and contains no scanner name

#### Scenario: the one-off merge closes existing extras with the duplicate reason

- **Given** two open issues carrying `CVE-1` in `numpy`, #120 (trivy marker) and #900 (grype marker)
- **When** `make security-dedupe` runs
- **Then** #120's body carries both markers
- **And** #900 is closed with `state_reason=duplicate` and a comment naming #120

#### Scenario: the whole board is paged through an endpoint that accepts a page

- **Given** a board with more than `BOARD_PAGE` open security issues
- **And** `gh issue list` has no `--page` flag (measured, gh 2.106.1)
- **When** the tracker reads the board
- **Then** each page is fetched from `repos/<repo>/issues?state=…&labels=…&page=N` until a page
  comes back short, so findings past row 100 are matched, not re-filed
