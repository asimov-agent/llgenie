## ADDED Requirements

### Requirement: A scanner a run built as a deferral stays a deferral for the rest of the run

`scripts/security_scan.py` SHALL record every scanner ref it builds locally as a deferral, with the
digest the daemon reports for it, in a file inside the run's reports directory. A later resolution of
that ref SHALL take the deferral path — proving the local copy against the recorded built digest —
instead of asking the registry for an index of a ref that was never published. The registry digest
verification (issue #2609) SHALL still run for a ref that IS published.

#### Scenario: A later step honours the deferral built by an earlier one

- **WHEN** one step built `ghcr.io/<owner>/<repo>/syft:<tag>` locally because the pull failed, and a
  later step resolves the same ref and finds it in the daemon
- **THEN** no registry index query is made for that ref
- **AND** the log names the ref and the digest this run built for it

#### Scenario: A local copy that is not the deferral this run built is refused

- **WHEN** the daemon's digest for a deferred ref differs from the digest recorded when it was built
- **THEN** the scan exits non-zero naming both digests

#### Scenario: A published ref is still verified against the registry

- **WHEN** a ref has no deferral record and the pull succeeds
- **THEN** the recorded `image_digest` is compared with the registry manifest index, and a moved tag
  exits non-zero naming both digests (issue #2609)

### Requirement: Each published scan artifact is fetched into its own directory

`scripts/fetch_published_scans.py` SHALL download every `published-scan-*` artifact of a publish run
into a directory named for that artifact, so two artifacts of the same run carrying a file with the
same name cannot collide. It SHALL walk the successful publish runs newest-first and stop as soon as
every engine x variant cell the publish lane builds has a report.

#### Scenario: Two same-named reports from one run both land

- **WHEN** a publish run uploads two `published-scan-*` artifacts that both contain a file named
  `image-<something>.cdx.json`
- **THEN** both are extracted, each under its own directory
- **AND** the fetch does not report either artifact as missing

#### Scenario: The walk stops when coverage is complete

- **WHEN** every published cell has a report after the newest N runs
- **THEN** the fetch downloads nothing further and reports the number of runs it read

#### Scenario: A failed download is named as a failed download

- **WHEN** `gh run download` exits non-zero for an artifact that exists
- **THEN** the log prints the real error and the artifact name, never the words "no published-scan-*
  artifact"

#### Scenario: A run legitimately carrying no artifact is not an error

- **WHEN** a successful publish run uploaded no `published-scan-*` artifact
- **THEN** the fetch continues to the next run and says so
