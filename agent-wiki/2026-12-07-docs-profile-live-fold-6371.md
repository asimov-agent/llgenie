# 2026-12-07 — documentation lane fold: live prose into the tree (#6371)

**Verified against the spec.** `openspec/changes/docs-profile-live-fold/specs/agent-profile-sync/spec.md`
requires the documentation lane's Hermes profile to be a byte-for-byte copy of
`agents/llgenie-documentation-maintainer/`, with the live-only text folded into the tree rather than
forced through the sync.

**What was measured.** On `main` at `2ef29b02c72c2a3982cc3dc4c0b8a850cacd3d8c`,
`make -s sync-agent-profile PROFILE=llgenie-documentation-maintainer CHECK=1` reported "2 of 33 file(s)
differ" with the live copies larger in both cases (SOUL 24,180 b vs tree 23,389 b;
`skills/llgenie-docs-maintainer/SKILL.md` 100,812 b vs 100,213 b), and the guard printed two
`TRUNCATED?` warnings: sync is one-way (tree → live), so a live-only edit is a finding in
`scripts/check_agent_profiles.py` (issue #791).

**Key decisions.**

- `agents/llgenie-documentation-maintainer/skills/llm-wiki/SKILL.md` now carries the Karpathy skill
  with a "Repo mapping" table binding each layer to a `make` target, so the wiki lane — not only the
  planner — preload it (issue #6371).
- The fold is textual, not behavioural: the `make wiki-schema-baseline` stage, `make check-fleet-entity-pages`
  beside `make check-wiki-entities`, the merge-state field-name traps and the "*measured* current live md5"
  wording all move into the committed copies. See [[llgenie-documentation-maintainer]] for the lane's contract.
- One live sentence is **not** folded: the profile told the lane to recover a red lane with
  `gh run rerun <id> --failed`. That contradicts the CI-discipline rule (issue #2701) forbidding
  queue-pumping, so the tree states the sanctioned recovery instead — file the drift, push the re-pin,
  keep the PR open.
- The fold had to fit the ratchet: `SKILL_MAX_CHARS = 100_000` (`scripts/agents_budget.py`) and a
  shrink-only SOUL row of 180 lines in `data/agents-budget-baseline.json`. The first fold overshot —
  folding the live sentences took `skills/llgenie-docs-maintainer/SKILL.md` to 100,015 chars, which
  `check-agent-profiles` reddens as `skill-size` and which makes `skill_manage` refuse every later
  patch to that file. The remedy the gate names is to move sections into `references/`, never raise
  the cap: the "check-docs green is not ci-lint green" paragraph now lives in
  `references/lint-and-gates.md` with a one-line pointer in SKILL.md, and the wiki bullet in SOUL.md
  states the same six targets in four lines instead of six. Measured after that: SKILL 99,115 chars,
  SOUL 180 lines, `make -s check-agents-budget` rc 0 (the tension #6357 named).

**Current status.** After the fold, `make -s sync-agent-profile PROFILE=llgenie-documentation-maintainer`
writes the tree into the profile ("35 copied and read back as written") and `CHECK=1` reports "OK: 35
file(s) of agents/llgenie-documentation-maintainer match /home/asimov/.hermes/profiles/llgenie-documentation-maintainer
byte for byte"; `make -s check-agent-profiles-ratchet` is rc 0 and the lane no longer appears as a
live-longer finding.
