# Tasks: rebase-conflict-writable-checkout

- [x] 1. `mk/bots.mk`: add `rebase-bot-agent-ownership` granting the image runtime uid/gid write
      access and restoring the invoking uid after the leg, on success and failure; document the
      target in `docs/BOTS.md`.
- [x] 2. `scripts/rebase_bot.sh`: call the ownership seam around the agent leg, ask the agent to
      stage directly or publish a resolved copy under `.rebase-resolution/`, install only
      verified artifacts, and capture the real failure cause in the PR comment.
- [x] 3. `.hermes/skills/rebase-conflict/SKILL.md`: document the direct-write path and the
      artifact handoff contract and its verification rules.
- [x] 4. Regression tests (sabotage-verified): published artifact staged and rebase completed;
      no-artifact abort; marker-bearing artifact refused; failure comment names file/EACCES;
      ownership seam granted and restored; the restore leg cannot erase the captured cause.
- [x] 5. Dated `agent-wiki/` note, `docs/changes.d/` row, regenerated `CHANGES.md`, and gates
      `make test-unit`, `make check-workflows`, `make check-docs`, `make openspec-validate`.
