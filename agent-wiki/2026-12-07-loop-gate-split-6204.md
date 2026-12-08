# The Loop gate moves out of AGENTS.md into a rule file (issue #6204)

Verified against `origin/main` `8dc5e591d` on 2026-12-07.

## What was measured

- `AGENTS.md` on `origin/main` `a5cf9d606`: 1,602 lines, of which lines 300–567 — 568 lines, 35.5% of
  the file — are the one `## Loop gate (run before claiming done — B20-equivalent)` section.
- Every session loads that root file, so a lane that never runs the loop still pays for its 568 lines.
- Eleven `###` sub-rules live inside it (offsets 25, 46, 161, 269, 301, 323, 351, 420, 441, 491, 535
  within the section).
- `grep -rn 'Loop gate' scripts/ tests/ mk/ .github/` returns nothing: no gate greps the section, so
  moving it costs no consumer a regex — only `scripts/check_docs.py:124` (`RULE_DOCS = ("AGENTS.md",
  "README.md")`) reads the root file as a rule corpus, and the append-point sentence stays in the root
  pointer.

## The decision

The section moved verbatim into `agents/rules/loop-gate.md` (567 lines, 37,645 bytes) so a rule dispute
can cite one file, and `AGENTS.md` keeps a five-line pointer naming the section, `make loop` and the
link. Nothing was rewritten: the eleven sub-rule headings are byte-identical, which is what
`tests/test_agents_rules_split.py` asserts.

The split is only worth keeping if it holds, so `scripts/agents_audit.py` owns the shape:

- `make agents-audit` prints the census (root lines/bytes, number of `##` sections, the largest root
  section, every file under `agents/rules/`, and whether the root file links it) and exits 0 whatever it
  finds.
- `make check-agents-audit` fails RED on a root section longer than `ROOT_SECTION_MAX_LINES = 160`, a
  link to a rule file that does not exist, a rule file nothing links, or a rule file with no `# `
  heading. The ceiling is the largest root section *after* the split (the Git workflow section, 159
  lines), so it cannot be gamed by splitting further and re-measuring.

Both targets are wired into `scripts/ci_unit.py`'s `MAKE_SEQUENCE` and classified `DEFERRED` in
`scripts/issue_bot_gates.py` (issue #475), and `scripts/agents_audit.py` sits in the `Structural gates`
package layer (issue #795).

## Status

Filed as issue #6204, first lane of umbrella #6203. `make check-agents-audit` reports
`AGENTS.md has 31 sections, none over 160 lines, and every rule link resolves`; the root file is now
1,050 lines / 73,021 bytes.

Related: [[2026-12-06-agents-budget-6205.md]], [[2026-12-06-wiki-schema-contract-6193.md]].
