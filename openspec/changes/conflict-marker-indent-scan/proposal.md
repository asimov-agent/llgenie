# conflict-marker-indent-scan — proposal

Issue: [#6512](https://github.com/asimov-agent/llgenie/issues/6512)

## Why

`scripts/check_conflict_markers.py` (issue #5040) reads a conflict marker only at **column 0**. That
rule was written to avoid false positives on indented prose, and it works for the shape it was born
from: `mk/bots.mk` line 420 landed on `main` with `>>>>>>> 1c88475ea (...)` at column 0. But a
half-resolved conflict does not always land at column 0. Measured 2026-12-08 against `origin/main`
head `f1de7cadc5499a6046c2d62cb87b53d7c64f2c29`:

- `openspec/changes/bots-mk-conflict-marker/proposal.md:10` carries an indented `>>>>>>> 1c88475ea`
  inside a fenced code block. The gate sees nothing, because the marker is indented.
- In this session the rebase of `fix/main-ruleset-schema` left a live `<<<<<<< HEAD` / `=======` /
  `>>>>>>>` triple in `agent-wiki/log.md`. `check-pr-conflict-markers` caught it only because the
  added lines sat at column 0 — a marker introduced inside an indented block (a YAML list item, a
  fenced snippet in a spec, a Makefile recipe line) would have passed the same gate.

The consequence: an unresolved merge artifact can ride a lane to `main` and then break the very file
that carries it, exactly the failure #5040 was filed to prevent, and the widened class is invisible
to the current scan.

## What Changes

- **The marker regex matches at any indentation.** A line whose stripped content is exactly
  `<<<<<<<`, `=======` or `>>>>>>>` (optionally with a trailing label) is a marker wherever it sits.
  The rule stays anchored to the *whole line*: `<<<<<<<` embedded in a sentence or a string literal
  is not a marker, so indented prose and code that merely contains the characters is not a finding.
- **A bare `=======` line is exempt only when it is a setext heading.** A run of exactly seven
  equals that underlines a heading (the previous line is non-blank) stays legal; one that follows a
  blank line — the residue of a conflict where only the separator survived — is a finding.
- **`check` and `report` keep their exit contract** (report prints, check fails), and the dated
  allowlist in `tests/fixtures/conflict-marker-exceptions.json` continues to exempt a fixture that
  legitimately carries a marker, with the same staleness rule.
- **The diff-side gate inherits the widened rule**: `diff-check` reads the same `MARKER` regex, so a
  marker added at column 4 is refused before the squash lands.

## Not covered

- Rewriting the historical indented marker inside
  `openspec/changes/bots-mk-conflict-marker/proposal.md` is left to its own lane; the allowlist
  records it as an intentional, dated exception so the gate is green today and honest tomorrow.
