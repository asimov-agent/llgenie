# Spec Delta: agent-image-cli-pin

## ADDED Requirements

### Requirement: The docker CLI in the agent and test images comes from a pinned upstream stage

The agent image and the test image SHALL obtain the docker CLI from a version-pinned upstream CLI
stage, never from the distro `docker.io` package, and both images SHALL name the same CLI version.

#### Scenario: the distro deb is gone

- **Given** `containers/agent/Dockerfile` is read as text
- **When** it is searched for `docker.io`
- **Then** no match is found, because the distro deb ships the Go 1.24.4 binary the scan reports

#### Scenario: the CLI stage names an explicit version

- **Given** the `COPY --from=docker:<tag>` stages of the agent Dockerfile
- **When** the tags are collected
- **Then** every tag is a dotted version (`29.10.1-cli`, not `29-cli`) at or above `29.10.1`

#### Scenario: the two images agree

- **Given** the CLI stages of `containers/agent/Dockerfile` and `containers/test/Dockerfile`
- **When** their versions are compared
- **Then** the sets are equal and non-empty, so a finding cleared in one image is cleared in the other
