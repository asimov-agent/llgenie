# 2026-11-30 — the check-workflows documented-exemption-count rule is now in the gate-contract docs (#3490)

`docs/SECURITY.md` owns the claim that the `workflows` map has a fixed number of entries, and
`scripts/check_workflows.py` enforces it since #3168 (PR #3188). That change added a `docs/changes.d/`
row and an `agent-wiki/` note for the gate itself, but the prose that tells a reader what
`make check-workflows` refuses kept its pre-#3168 wording: the gate-contract enumeration in
`docs/ARCHITECTURE.md` (the `make check-workflows` parenthetical and the Structural gates row), the
make-target table row and command list in `docs/BOTS.md`, and the "It fails when" paragraph in
`docs/SECURITY.md` all named the parse / newline / `name:` / roster / actionlint refusals with no
count clause.

At `origin/main 9879e68cc5d68a00b693bf4aabc84555eaee7259` this was still measurable:
`grep -c 3168 docs/ARCHITECTURE.md docs/BOTS.md docs/SECURITY.md` returned `0 / 0 / 0`. A `change->note`
row firing for #3168 was not evidence the rule's own doc had been updated — the written contract a
planner or reviewer reads still omitted the refusal. This is the #3480 / #3483 / #3487 class of
gate-contract staleness, on the `check-workflows` row.

This change adds an additive clause to each of the five locations, citing #3168, stating that the
documented `docs/SECURITY.md` count must equal the `tests/fixtures/workflow-run-exemptions.json`
roster and that a missing count sentence is a finding. Every existing refusal and issue citation
(#330, #349, #329, #2116, #2294, #2293) is kept verbatim; the count value (36) and the fixture are
untouched. No gate, exemption, workflow or roster changed — documentation only. The #3168 note trio
(`agent-wiki/2026-11-29-doc-exemption-count-gate-3168.md`, its `docs/changes.d/` row and the
`CHANGES.md` index row) is referenced, not duplicated; this note records the doc-contract fix.

The `docs/BOTS.md:421` row sits inside the generated `bots-targets` block, so its source is the
`##` help line on `check-workflows` in `mk/gates.mk` (issue #681). That help string was updated with
the same clause and the table regenerated with `make bots-targets-index`; no gate logic, target or
recipe changed — `scripts/check_workflows.py check` remains the recipe line.

Verification: `grep -c 3168 docs/ARCHITECTURE.md docs/BOTS.md docs/SECURITY.md` is non-zero for all
three files, and `make -s check-docs check-workflows` exits 0 at the committed head. Implemented by
`llgenie-architect` on issue #3490; the planner routes the review to `llgenie-pr-reviever`.
