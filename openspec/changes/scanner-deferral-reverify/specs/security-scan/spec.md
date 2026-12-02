# Spec delta: security-scan

## ADDED Requirements

### Requirement: a ref built by this run is verified against the build, not the registry

`scripts/security_scan.py` MUST record every scanner ref it builds locally as a deferral (issue #2518), and every later resolution of that same ref in the same run MUST verify the image through the deferral path instead of querying the registry for an index digest it does not have. A ref obtained from the registry MUST still be checked against the `digests.json` record (issue #2609).

#### Scenario: the deferral ref is resolved twice in one run

- **Given** a scanner ref whose tag is not published, so the first resolution is a deferral build
- **When** the same ref is resolved again later in the same run
- **Then** the resolution returns the pinned ref, no registry index query is made for it, and the scan continues

#### Scenario: a published ref whose digest moved is still refused

- **Given** a registry-served ref whose index digest no longer matches `digests.json`
- **When** `ensure_image` resolves it
- **Then** the scan exits non-zero naming both digests (issue #2609)

## MODIFIED Requirements

None. The deferral path (issue #2518), the digest proof (issue #2609) and the "never a silent skip" rule (issue #2706) are unchanged: every target is still scanned, and every deferral still prints the digest it built.
