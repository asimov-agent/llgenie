# The agent image's installer pin is measured, not trusted (issue #6225)

`containers/agent/Dockerfile` fetches the Hermes installer over an unversioned URL
(`ARG HERMES_INSTALL_URL`) and verifies the bytes against `ARG HERMES_INSTALL_SCRIPT_SHA` before
running them (issue #2958). A pin that has aged kills a 60-minute build at the verify step — main
run 47613313178 (2026-12-06) died exactly that way, and the issue-bot runs that followed failed at
`make agent-image-source-check` because the published `:latest` image pre-dated the drift.

The lane measures it instead:

| target | what it does |
|---|---|
| `make agent-image-installer-sha` | fetches the pinned URL, prints the live sha256, exits 0 when it equals the pin, 1 when it differs |
| `make agent-image-push-check` | the credential proof that runs before it (issue #335) |
| `make publish-agent-image` | the build the measurement protects |

`publish-agent-image.yml` runs the measure BEFORE the build, so a stale pin is a seconds-long red.

When the target reddens: `curl -fsSL <url> | sha256sum`, bump `ARG HERMES_INSTALL_SCRIPT_SHA` in
the same commit (the Dockerfile is a hash input, so the image tag moves with the pin), and never
rerun the lane to make the red disappear.
