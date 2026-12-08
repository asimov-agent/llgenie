# Spec Delta: agent-image-pin-cadence

## ADDED Requirements

### Requirement: The fleet freshness report shall state the agent image's installer pin and its age

For every repository tree that contains `containers/agent/Dockerfile` with an
`ARG HERMES_INSTALL_SCRIPT_SHA="<64 hex>"` declaration, `make fleet-docs-freshness-report` SHALL print
that pin, the date its bytes were last measured (read from the `Measured <date> against <url>` stamp in
the same file), and the age of that stamp in days. When the stamp is older than `PIN_MAX_AGE_DAYS`
(7 days), the report SHALL name the finding `installer-pin-aged` with the file path and the
`make agent-image-installer-sha` re-measure command. The report target SHALL still exit 0.

#### Scenario: a pin whose stamp has aged

- **Given** an agent Dockerfile that pins installer bytes and stamps them as measured 30 days ago
- **When** `make fleet-docs-freshness-report` runs
- **Then** the output names `installer-pin-aged`, the file, "30 days" and `make agent-image-installer-sha`
- **And** the target exits 0

#### Scenario: a pin measured today

- **Given** an agent Dockerfile whose pin stamp carries today's date
- **When** `make fleet-docs-freshness-report` runs
- **Then** the pin line reports `0 day(s) ago` and no `installer-pin-aged` finding appears

### Requirement: The fleet freshness gate shall fail only on a pin with no provenance

`make check-fleet-docs-freshness` SHALL fail RED when the agent Dockerfile declares no installer pin,
or declares one with no `Measured <date> against <url>` stamp, or a stamp whose date is not an ISO
date. It SHALL NOT fail on the age of a stamped pin.

#### Scenario: an unstamped pin

- **Given** an agent Dockerfile that pins installer bytes with no measurement stamp
- **When** `make check-fleet-docs-freshness` runs
- **Then** the gate exits non-zero and names `installer-pin-unstamped` with the file and the re-measure command

#### Scenario: an aged but stamped pin

- **Given** an agent Dockerfile stamped 30 days ago
- **When** `make check-fleet-docs-freshness` runs
- **Then** the gate exits 0, because age is a cadence warning rather than a contradiction
