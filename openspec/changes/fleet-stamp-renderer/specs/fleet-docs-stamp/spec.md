## ADDED Requirements

### Requirement: Fleet stamps are rendered, not hand-written

A make target SHALL re-derive every fleet denominator from the tree and rewrite each fleet document's
`Measured <date> against <sha>` line and `<!-- fleet-measure: ... -->` claim block in place, so a lane
never edits a measurement by hand.

#### Scenario: A stale count is repaired in one step

Given: a fleet document asserting a count the tree no longer supports
When: `make fleet-docs-stamp` runs
Then: every asserted count matches the tree, and `make check-fleet-docs-freshness` exits 0

#### Scenario: A document with no stamp gains one

Given: a fleet document carrying neither a measurement line nor a claim block
When: `make fleet-docs-stamp` runs
Then: both are written, and the gate reports no finding

#### Scenario: Re-stamping is idempotent

Given: a document already stamped with the tree's numbers
When: `make fleet-docs-stamp` runs again on the same tree
Then: the document's text is unchanged

### Requirement: The gate names its own repair step

Every `check-fleet-docs-freshness` finding SHALL name `make fleet-docs-stamp` as the repair.

#### Scenario: A stale finding points at the renderer

Given: a fleet document whose asserted counts are stale
When: `make check-fleet-docs-freshness` runs
Then: the finding text contains `make fleet-docs-stamp`
