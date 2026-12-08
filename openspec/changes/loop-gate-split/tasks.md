# Tasks

- [x] `agents/rules/loop-gate.md` carries the 568-line Loop-gate section verbatim (567 lines, 37,645
  bytes, eleven `###` sub-rules) and `AGENTS.md` keeps a pointer with `make loop` and the link
- [x] `scripts/agents_audit.py` implements `report` (prints the census, exits 0) and `check` (fails RED
  on a root section over `ROOT_SECTION_MAX_LINES = 160`, a dangling rule link, an orphan rule file, or
  a rule file with no `# ` heading)
- [x] `make agents-audit` and `make check-agents-audit` are declared in `mk/gates.mk` with `##` help
  lines and `.PHONY`, and both are wired into `scripts/ci_unit.py`'s `MAKE_SEQUENCE`
- [x] `scripts/issue_bot_gates.py` classifies both targets, `scripts/package-layers.json` places
  `agents_audit` in `Structural gates`, and `docs/BOTS.md` documents the split in prose
- [x] `tests/test_agents_rules_split.py` asserts the section left the root file, the rule file exists,
  and all eleven sub-rule headings are present; `tests/test_no_skip_guard.py` now reads the root file
  plus `agents/rules/*.md` as one corpus
- [x] `tests/test_ci_unit_stage.py` is re-anchored to the 76-command sequence with the two insertions
  named against issue #6204
- [x] `openspec/changes/loop-gate-split/` (proposal, spec delta, tasks) validates:
  `NAME=loop-gate-split make openspec-validate` rc=0, and `make -s check-agents-audit` rc=0 reports
  "31 sections, none over 160 lines, and every rule link resolves"
- [x] `make -s lint check-docs check-wiring check-workflows check-wiki-schema check-wiki-index
  check-wiki-graph check-wiki-entities check-agents-budget check-package-layers check-fleet-docs-freshness
  check-fleet-sop check-issue-bodies check-agent-skills check-report-hygiene` all rc=0 on this tree
- [x] `~/llama-gguf-tools/.venv/bin/python3 -m pytest tests/test_agents_rules_split.py
  tests/test_no_skip_guard.py tests/test_ci_unit_stage.py tests/test_package_layers.py
  tests/test_agent_profiles.py -q` rc=0
