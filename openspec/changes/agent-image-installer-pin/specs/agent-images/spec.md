## ADDED Requirements

### Requirement: The agent image lane measures its installer pin before it builds

The publish lane SHALL measure the bytes the agent image's installer URL serves against the sha256
pinned in `containers/agent/Dockerfile`, through `make agent-image-installer-sha`, and run that
measure BEFORE `make publish-agent-image`. The target SHALL exit 0 when they agree and 1 when they
differ.

#### Scenario: The pin still matches the served installer

- **Given** `containers/agent/Dockerfile` pins `ARG HERMES_INSTALL_SCRIPT_SHA` to the sha256 of the
  bytes `ARG HERMES_INSTALL_URL` serves
- **When** `make agent-image-installer-sha` runs
- **Then** the target prints `[ci-images] installer-sha OK: <url> serves exactly the pinned sha256 <pin>`
- **And** it exits 0

#### Scenario: The upstream installer changed and the pin is stale

- **Given** a `containers/agent/Dockerfile` whose pinned sha256 differs from the installer bytes
- **When** `make agent-image-installer-sha` runs
- **Then** the target names both hashes and the re-measure command
- **And** it exits 1

#### Scenario: The measure precedes the build in the lane

- **Given** `.github/workflows/publish-agent-image.yml`
- **When** its steps are read in order
- **Then** `make agent-image-installer-sha` appears before `run: make publish-agent-image`

### Requirement: The published pin is the installer measured on the day of the change

The sha256 pinned in `containers/agent/Dockerfile` SHALL equal the sha256 of the installer the URL
serves at the time the lane lands, so the image the fleet pulls installs from bytes the repo has
measured.

#### Scenario: The live installer is measured against the committed pin

- **Given** the committed `containers/agent/Dockerfile` on the branch head
- **When** the test fetches `https://hermes-agent.nousresearch.com/install.sh` for real
- **Then** `scripts/ci_images.py installer_sha()` returns 0
