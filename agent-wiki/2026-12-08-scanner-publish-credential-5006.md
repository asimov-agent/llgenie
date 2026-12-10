---
type: tooling
status: reviewed
last-reviewed: 2026-12-08
date: 2026-12-08
issue: 5006
related: ["[[2026-10-27-scanner-images]]", "[[2026-10-27-security-scan-workflow]]"]
---

# The scanner publish uses the credential that can create a package (issue #5006)

**What was measured.** `security-images.yml` logged in to GHCR with the Actions **job** token and
passed it to `make ci-security-images` as `GHCR_TOKEN`. Main run **48087487125** (schedule,
2026-12-08T14:56Z, rulebook `2bd3162c3`) printed
`[ci-images] push-check asimov-agent/llgenie/syft: the credential CANNOT push (403): {"errors":[{"code":"DENIED","message":"permission_denied: write_package"}]}`
and exited 2 through `mk/ci.mk:16`. The publish decision is the tag's existence, and three of the four
scanner tags are on GHCR — grype `075106faf4ba`, semgrep `5954e2aad609`, trivy `0abec50ba0db` — while
syft's content-hash tag `1844da087d23` is absent (`docker manifest inspect`, 2026-12-08). Issue #5006
recorded the identical refusal on run 46754808092 and left the principal question open.

**Key decisions.** The same `scripts/ci_images.py::pushcheck` seam, run locally against the live
registry with the owner credential (the PAT behind `secrets.BUMP_TOKEN`), answers
`202 the credential may push` for `agent`, `grype`, `syft` and a brand-new package name — so the
blockage is the identity, not the registry. The lane therefore publishes with `secrets.BUMP_TOKEN`,
authenticates as `github.repository_owner`, and refuses to run when that secret is empty instead of
silently falling back to the job token. `pushcheck` now names the environment variable it read, so a
refusal says which principal was refused.

**Status.** The login step and the `GHCR_TOKEN` env of the `make ci-security-images` step both carry
`secrets.BUMP_TOKEN`; `tests/test_scanner_images.py` pins it and forbids `GHCR_TOKEN: ${{ secrets.GITHUB_TOKEN }}`
in that lane; `tests/test_ci_images.py::test_pushcheck_names_the_credential_it_probed` covers the
precedence and the refusal wording. Whether the other GHCR-publishing legs
(`publish-agent-image.yml`, `engine-build.yml`, `registry-liveness.yml`) need the same switch is
filed as its own issue, https://github.com/asimov-agent/llgenie/issues/6564, not folded into this one.
