# Tasks: soul-names-its-targets

- [x] Read each issue's measured claim (#6221, #6226, #6229) and confirm the gate exists in the Makefile.
- [x] Add the wiki index bullet to `agents/llgenie-documentation-maintainer/SOUL.md`.
- [x] Add the instruction-budget bullet to the same SOUL.
- [x] Add the installer-pin bullet to `agents/llgenie-ci-pipelines-maintainer/SOUL.md`.
- [x] Add the maintenance-log bullet to `agents/llgenie-status-keeper/SOUL.md`.
- [x] Offset every addition so no SOUL grows past its `data/agents-budget-baseline.json` row: `make -s check-agents-budget` rc=0.
- [x] Write the dated wiki record and its `docs/changes.d/` fragment, re-render the index and graph: `make -s wiki-index-build changes-index wiki-graph` rc=0.
- [x] Prove the gates: `make -s lint check-docs check-agent-skills check-agent-profiles-ratchet check-wiki-index check-wiki-schema check-wiring` rc=0 each.
- [x] Run the unit battery for the agent-instruction suite: `pytest tests/test_agent_profiles.py tests/test_agent_skills.py -q` rc=0.
- [x] Validate the change: `NAME=soul-names-its-targets make -s openspec-validate` rc=0.
