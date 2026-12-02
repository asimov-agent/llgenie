# registry-retention Specification

## ADDED Requirements

### Requirement: Superseded registry versions are pruned to the pinned set
The repository SHALL provide a make target that enumerates every version of every
container package it publishes and classifies it against a retention rule: a
version is KEPT when its tag set intersects the currently-pinned engine image
tags, when it carries the `latest` alias, or when it is among the newest
`--tool-keep` versions of its package; otherwise it is PRUNED.

#### Scenario: Dry run reports without deleting
- **WHEN** `make registry-tag-prune` is run without `GC=1`
- **THEN** it prints one `keep=/delete=` line per package and issues no DELETE
  request, exiting 0

#### Scenario: GC run deletes only pruned versions
- **WHEN** `make registry-tag-prune GC=1` is run
- **THEN** a DELETE request is issued only for versions classified PRUNED, and
  the current pins and `:latest` aliases are untouched

#### Scenario: A pinned tag is never pruned
- **WHEN** a version's tags contain a tag resolving from the frozen engine params
- **THEN** that version is classified KEPT regardless of its age

#### Scenario: The read is replayable and hermetic
- **WHEN** `pytest tests/test_registry_tag_prune.py` is run with a fake gh seam
- **THEN** the classification and the delete-only-under-`--gc` behaviour are proven
  without touching the live registry
