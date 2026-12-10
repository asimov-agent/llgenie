# Tasks

- [x] Read the failing lane end to end: main run 48087487125 prints the `write_package` 403 on `asimov-agent/llgenie/syft` and exits 2 (`make ci-security-images`), and issue #5006 records the same refusal on run 46754808092.
- [x] Prove which credential may write a package that does not exist yet: `scripts/ci_images.py::pushcheck` with the owner token returns 202 for `agent`, `grype` and `syft` (measured 2026-12-08 on `main` `2bd3162c3`); the Actions job token returns 403 `permission_denied: write_package`.
- [x] Switch the `security-images.yml` build job to `secrets.BUMP_TOKEN` for the GHCR login and for `GHCR_TOKEN`, authenticating as `github.repository_owner`, with an empty-secret guard that fails the step rather than falling back to the job token.
- [x] Make `pushcheck` print the environment variable the credential came from, so a refusal names the principal.
- [x] Update `tests/test_scanner_images.py::test_the_publish_step_is_handed_the_login_credential` to pin the owner credential and forbid the job token in the publish env.
- [x] Add `tests/test_ci_images.py::test_pushcheck_names_the_credential_it_probed` covering the GHCR_TOKEN-precedence, job-token-only, and refusal verdicts.
- [x] Record the landing in `agent-wiki/` as a dated note referencing issue #5006.
- [x] Prove the gates at the pushed head: `make lint`, `make check-workflows`, `make check-wiring`, `make openspec-validate NAME=security-image-push-credential`, `make lane-preflight`, and the unit battery (`/home/asimov/llama-gguf-tools/.venv/bin/python3 -m pytest -q tests/test_ci_images.py tests/test_scanner_images.py`).
