## Tasks

- [x] Commit `scripts/agent_jev_preflight.sh` as mode 100755.
- [x] Propagate the loop step's real exit code in `.github/workflows/fix-bot.yml`.
- [x] Add an independent guard for the preflight's `Permission denied` line.
- [x] Prove the negative control: old tree fails both new tests.
- [x] Prove the fixed tree: 38 passed; agent-image replay executes the preflight rc=0.
- [x] Add the note trio and OpenSpec change.
