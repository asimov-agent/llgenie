## ADDED Requirements

### Requirement: The census prose is rendered by the same code that checks it

The `docs/ARCHITECTURE.md` census sentence and every derived number in it MUST be rewritten from the
tree at the sha the document's `measured at <sha>` pointer names, by `scripts/check_architecture_census.py`,
so that the sentence a reviewer reads and the number the gate compares are computed once.

#### Scenario: A lane re-stamped the pointer and left the sentence behind

Given a `docs/ARCHITECTURE.md` whose tracked count is not the count of the tree at its own pointer
- When `make census-render` runs
- Then the document states the measured count, `make check-architecture-census` exits 0, and the
  render prints how many census claims it rewrote

#### Scenario: Rendering twice changes nothing

Given a document already rendered from its pointer
- When `make census-render` runs again
- Then the document is byte-identical and the render reports zero rewrites

#### Scenario: A pointer that is not a commit renders nothing

Given a document whose pointer names a ref the checkout does not contain
- When `make census-render` runs
- Then it exits 1 naming that ref and the document is left untouched

### Requirement: The derived arithmetic is derived, not asserted

The "named content dirs sum to N" and "the remaining N tracked files" clauses MUST be computed from
the measured census rather than written by hand, so the two numbers cannot disagree with the dir
cells printed beside them.

#### Scenario: The sum and the remainder are recomputed

Given a census whose per-dir cells are correct and whose sum and remainder are wrong
- When `make census-render` runs
- Then the sum equals the sum of the eight content dirs measured at the pointer and the remainder
  equals the tracked count minus that sum

### Requirement: Rendering is a renderer, not a gate

`make census-render` MUST exit 0 whenever it wrote what it could, and MUST never be the reason a lane
is red; only `make check-architecture-census` decides pass or fail.

#### Scenario: A clean tree renders without failing

Given a document whose census already matches the tree at its pointer
- When `make census-render` runs
- Then it exits 0 and prints the number of claims it rewrote
