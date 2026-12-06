# The agent image's installer pin aged, and the lane now measures it

Verified against `openspec/changes/agent-image-installer-pin/` on 2026-12-06, issue #6225.

**What was measured.** `main` run 47613313178 (publish-agent-image, 2026-12-06T05:29:27Z) failed in
the Dockerfile build with `[hermes-ci] install script content drift: sha256
8d965a522cc93defb2690c3928591fb0a2a8b85e8ed727efe385cf868a89068a != pinned
c73dad4dcf7c9ecadb98578e28cc763d23d7be3fa1b513545319038795493214`; `make publish-agent-image`
exited 2. Two issue-bot runs (47614778907, 47614779184) then failed at `make agent-image-source-check`
because the published `:latest` image pre-dates the drift. `curl -fsSL
https://hermes-agent.nousresearch.com/install.sh | sha256sum` on the host reproduced the live hash.

**Key decisions.** The pin stays in the Dockerfile (it is a build input, so the image tag moves with
it, issue #2958); the new thing is the measurement. `make agent-image-installer-sha` runs in
`publish-agent-image.yml` before the build, so a stale pin is a seconds-long red instead of a
60-minute one. The comparison is a function (`installer_drift(pin, body)`) so the failure mode is
testable without fetching, while one test still fetches the real URL — no mocked business logic.

**Current status.** The pin is `8d965a52...` measured 2026-12-06; the target is wired into the lane
and the README documents it.
