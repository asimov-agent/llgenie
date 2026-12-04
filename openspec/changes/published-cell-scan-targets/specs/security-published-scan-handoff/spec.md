# Spec Delta: security-published-scan-handoff

## ADDED Requirements

### Requirement: The daily image scan measures every published cell it has no report for

The daily published-image scan step SHALL derive its targets from the committed publish census: every
`engine x variant` cell that the publish lane builds and that has no folded report in the reports
directory for this run MUST be scanned by the pinned scanner images, addressed by the index digest the
registry serves for its pinned tag. The `containers/scanned-images.json` allow-list remains the
hand-owned roster and is scanned in addition to those targets.

#### Scenario: A published cell nobody else scans is scanned by the lane

- **Given** a published cell whose image has no `published-scan-*` report folded into the reports
  directory and no allow-list entry scanned this run
- **When** the image-scan step resolves its targets
- **Then** that cell appears in the target list as `<ref>@sha256:<64 hex>`
- **And** the step scans it with the pinned trivy, Syft and Grype images

#### Scenario: A cell already covered is not scanned twice

- **Given** a published cell whose digest-tagged publish report is folded into the reports directory
- **When** the image-scan step resolves its targets
- **Then** that cell is not re-scanned by the daily lane

#### Scenario: An unpublished ref fails the step rather than being skipped

- **Given** a published cell whose registry ref has no index digest
- **When** the image-scan step resolves its targets
- **Then** the step exits non-zero naming the ref
- **And** no scan proceeds undigested
