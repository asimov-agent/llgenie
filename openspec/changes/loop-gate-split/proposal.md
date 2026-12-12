# Change: move the Loop gate out of AGENTS.md into a linked rule file

## Why

`AGENTS.md` is loaded into every session, and one `## Loop gate (run before claiming done —
B20-equivalent)` section is 568 of its 1,602 lines (35.5%), measured on `origin/main` `a5cf9d606`
(issue #6204). A lane that never runs the loop still pays for those lines, and a rule dispute has no
file to cite. No gate greps the section (`grep -rn 'Loop gate' scripts/ tests/ mk/ .github/` returns
nothing), so the move costs no consumer.

## What Changes

- The Loop-gate section moves **verbatim** into `agents/rules/loop-gate.md`; `AGENTS.md` keeps a
  pointer naming the section, `make loop`, and the link.
- `scripts/agents_audit.py` owns the shape of the corpus: `make agents-audit` prints the census and
  exits 0; `make check-agents-audit` fails RED on a root `##` section longer than the measured ceiling
  (`ROOT_SECTION_MAX_LINES = 160`, the largest root section after the split), a dangling rule link, an
  unlinked rule file, or a rule file with no `# ` heading.
- Both targets are wired into `scripts/ci_unit.py`'s `MAKE_SEQUENCE`, classified `DEFERRED` in
  `scripts/issue_bot_gates.py` (issue #475), declared `.PHONY`, documented in `docs/BOTS.md`, and the
  module is placed in the `Structural gates` package layer (issue #795).
- `tests/test_agents_rules_split.py` proves the section moved and `tests/test_no_skip_guard.py` reads
  the corpus as root file plus rule files.

## Impact

The root instruction file drops from 1,611 to 1,050 lines (73,021 bytes), every durable rule becomes a
citable file, and the split is guarded against re-accumulation by a gate that cannot be gamed.
