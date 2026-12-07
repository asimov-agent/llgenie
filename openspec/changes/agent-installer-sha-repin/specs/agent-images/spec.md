# Spec Delta: agent-installer-sha-repin

## MODIFIED Requirements

### Requirement: The published pin is the installer measured on the day of the change

The sha256 pinned in `containers/agent/Dockerfile` SHALL equal the sha256 of the installer the URL
serves at the time the lane lands. When the upstream installer moves, the lane that lands after the
move SHALL re-measure the served bytes and write the new sha into `ARG HERMES_INSTALL_SCRIPT_SHA` in
the same commit, rather than leaving the detector to report a permanent drift.

#### Scenario: The live installer is measured against the committed pin

- **Given** the committed `containers/agent/Dockerfile` on the branch head
- **When** `scripts/ci_images.py installer_sha()` fetches `https://hermes-agent.nousresearch.com/install.sh` for real
- **Then** it returns 0

#### Scenario: The pin is written from the measurement, not carried forward

- **Given** a lane whose diff changes `ARG HERMES_INSTALL_SCRIPT_SHA`
- **When** the value is read alongside `curl -fsSL <url> | sha256sum` measured in the same lane
- **Then** the two strings are identical

#### Scenario: A drifted pin still reddens the gate

- **Given** a `containers/agent/Dockerfile` whose pinned sha256 differs from the installer bytes
- **When** `make agent-image-installer-sha` runs
- **Then** it names both hashes and the re-measure command
- **And** it exits 1
