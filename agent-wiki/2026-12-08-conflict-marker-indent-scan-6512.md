---
type: record
date: 2026-12-08
issue: 6512
pr: 6513
status: reviewed
---

# The conflict-marker gate now reads a marker at any indentation (issue #6512)

## What was verified against the spec

`openspec/changes/conflict-marker-indent-scan/specs/conflict-marker-gate/spec.md` requires the scan to
flag a line whose **stripped** content is exactly `<<<<<<<`, `=======` or `>>>>>>>` (with an optional
trailing label) at any leading indentation, while a marker embedded in a longer line stays content.
Each scenario has Given/When/Then and a named test in `tests/test_check_conflict_markers.py`:

- a tab-indented marker inside a Makefile recipe is a finding
  (`test_an_indented_marker_in_a_recipe_is_a_finding`);
- a marker inside a fenced snippet is a finding (`test_a_marker_inside_a_fenced_block_is_a_finding`);
- a quoted list entry and a sentence with chevrons in it are not findings
  (`test_an_indented_marker_is_content_not_a_finding`, `test_prose_containing_chevrons_is_not_a_finding`);
- a full conflict block reports every marker line it carries
  (`test_a_full_conflict_block_lists_every_marker_line`);
- a bare seven-equals setext heading still passes (`test_a_setext_heading_is_not_a_conflict`);
- the diff-side half refuses an added indented marker and still passes a clean patch
  (`test_a_recipe_marker_added_in_a_diff_is_refused`, `test_a_clean_diff_passes_the_merge_time_check`).

Measured before the change, against `origin/main` head `f1de7cadc5499a6046c2d62cb87b53d7c64f2c29`
(8105 tracked files): one file carries an indented marker -
`openspec/changes/bots-mk-conflict-marker/proposal.md:10`, the proposal that quotes the marker it
removed from `mk/bots.mk`. It is recorded in `tests/fixtures/conflict-marker-exceptions.json` with a
reason, a date and the issue, so the widened scan is green on the real tree and the exemption carries
its justification.

## Key decisions

- Indentation is not a defence: a marker is the whole line, so prose and string literals that merely
  contain the characters stay legal. The old column-0 rule existed only to avoid those false
  positives; the whole-line requirement replaces it.
- The file-level chevron requirement is kept, so a markdown setext heading (a bare `=======`) never
  trips the gate on its own.
- The exception is allowlist-driven and dated, like the hygiene and docs exceptions, and a stale
  entry still fails.

## Current status

`make check-conflict-markers` exits 0 on the tree; `make conflict-markers-report` prints the same
verdict. The unit lane runs the gate at `scripts/ci_unit.py:77`. PR #6513 carries the change.
