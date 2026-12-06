## Tasks

- [x] Create the OpenSpec change (proposal + spec with Given/When/Then scenarios)
- [x] Re-measure the installer: `curl -fsSL https://hermes-agent.nousresearch.com/install.sh | sha256sum` and bump `ARG HERMES_INSTALL_SCRIPT_SHA` in `containers/agent/Dockerfile`
- [x] Implement `installer_pin`, `installer_url`, `installer_drift`, `installer_sha` in `scripts/ci_images.py` and the `installer-sha` subcommand
- [x] Add `make agent-image-installer-sha` to `mk/images.mk` and declare it `.PHONY` in the `Makefile`
- [x] Run the measure before the build in `.github/workflows/publish-agent-image.yml` (header flow + step)
- [x] Document the target in README.md and regenerate `docs/BOTS.md`'s target table with `make bots-targets-index`
- [x] Add the tests: live pin match, hermetic stale-pin drift, lane ordering before the build
- [x] Record the landing in `agent-wiki/` and its `docs/changes.d/` fragment
- [x] Name the new target in the owning lane's skill entry point (`references/agent-image-installer-pin.md` + the SKILL.md link); the SOUL bullet is its own item, https://github.com/asimov-agent/llgenie/issues/6226
- [x] Verify: `make agent-image-installer-sha` exits 0 and `pytest tests/test_agent_image_refresh.py` passes in the test image (73 passed in the widened battery)
