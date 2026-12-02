## ADDED Requirements

### Requirement: a manifest probe distinguishes an absent manifest from an unreachable registry
Every registry manifest probe used by the pin/launcher gates SHALL return, on failure, a reason
that names which of the two cases occurred: `manifest unknown` when the registry answered the
manifest request with 404, and `registry unreachable: <error>` when the request itself failed
(token fetch failed, the connection dropped, or any non-404 status answered). A transport
failure SHALL never be reported as a missing manifest.

#### Scenario: a 404 is an absent manifest
- **WHEN** the registry answers the manifest HEAD with 404
- **THEN** the probe returns no digest and a reason that classifies the ref as manifest-unknown

#### Scenario: a dropped connection is not an absent manifest
- **WHEN** the manifest request raises a socket/HTTP transport error
- **THEN** the probe returns no digest and a reason that classifies the ref as unreachable

### Requirement: an unreachable ref is retried before it is judged
A probe whose failure is classified as unreachable SHALL be retried up to a bounded number of
attempts (default 3) with increasing backoff before the gate reports a verdict; a probe that
succeeds on any attempt resolves the ref. A `manifest unknown` is definitive and is not retried.
The retry count is configurable (the probe accepts the attempt count) so the hermetic tests can
run it without sleeping.

#### Scenario: a transient reset resolves on the second attempt
- **WHEN** a ref's first probe fails as unreachable and its second probe returns a digest
- **THEN** the gate reports the ref PUBLISHED and neither reddens the check nor files anything

#### Scenario: a persistent outage stays inconclusive
- **WHEN** every attempt for a ref fails as unreachable
- **THEN** the check exits non-zero, prints an `UNREACHABLE` line naming the ref and the error,
  and prints no `NOT PUBLISHED`, no `[select]` and no `[aliasmove]` line for it

### Requirement: the pin gate and the launcher check act only on manifest-unknown refs
`make check-engine-pins-published` and `make check-engine-launchers --check-registry` SHALL count
a ref as unpublished only when its manifest is definitively unknown. An unreachable ref is
reported separately as inconclusive: it reddens the gate, produces no dispatch contract line and
no tracking issue, and the `registry-liveness` filer names it as inconclusive rather than
exiting "gate red but no NOT PUBLISHED named".

#### Scenario: the fleet gate survives one reset
- **WHEN** the committed-scope sweep hits a reset on one cell and the retry resolves it
- **THEN** the sweep exits 0 with every cell PUBLISHED and no `[select]` line in its output

#### Scenario: the filer does not file for an outage
- **WHEN** the launcher check's registry leg reports only unreachable refs
- **THEN** no tracking issue is filed and the filer step exits 0 naming the inconclusive refs
