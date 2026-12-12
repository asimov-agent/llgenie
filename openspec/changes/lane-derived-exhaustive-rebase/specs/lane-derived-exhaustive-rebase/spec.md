# lane-derived-exhaustive-rebase

## ADDED Requirements

### Requirement: the derived-only rebase resolution is exhaustive
The `rebase` function in `scripts/lane_derived.py` SHALL resolve conflicts by looping until no unmerged path remains, not by resolving one detected set and continuing once. After resolving the detected conflicts it SHALL re-read `git diff --name-only --diff-filter=U` and, while that list is non-empty, resolve every path that is in `DERIVED_FILES` and loop again. The function SHALL exit non-zero only for a path that is NOT in `DERIVED_FILES`, and the failure message SHALL name that path.

#### Scenario: derived conflicts in several derived files at once
- **WHEN** a rebase stops with unmerged derived paths (e.g. `agent-wiki/index.md`, `data/wiki-graph-baseline.json`, `data/wiki-graph.json`)
- **THEN** each is resolved via `lane_derived.rebase_resolution`, the loop re-reads the unmerged list, and the rebase completes without a manual `git rebase --continue`

#### Scenario: a conflict on a non-derived path
- **WHEN** an unmerged path is NOT in `DERIVED_FILES`
- **THEN** the function exits non-zero naming that path, rather than silently leaving it unmerged

### Requirement: the failure message carries git's reason
The failure message on a rebase that does not finish SHALL carry `git rebase --continue`'s stderr, not a bare 'did not finish'.

#### Scenario: continue reports a concrete error
- **WHEN** `git rebase --continue` fails with stderr
- **THEN** that stderr is printed so the operator sees git's reason, not only the bare message
