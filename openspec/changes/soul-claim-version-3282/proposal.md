# Claim-before-write-back rule versioned in the reviewer charter (#3282)

The claim-before-write-back duty was added to the reviewer skill body and to
`docs/BOTS.md` by #3272, but `agents/llgenie-pr-reviever/SOUL.md` was not changed.
The SOUL states what the lane runs under; the skill is only the how. A rule that
lives behind the skill hop can be dropped when the skill is refactored, and the
standing docs audit measured the same shape as a sync-loss risk (#2371/#791):
the nine skill lines and `references/verdict-writeback-claim.md` existed in the
live profile with no tree counterpart, so a tree→live sync would silently delete
them. This change folds those live-only files into the tree, keeps the skill,
the reference and `docs/BOTS.md` naming the same three commands, and records the
exact SOUL paragraph the lane is required to run under. The SOUL file itself is
a host-protected agent-instruction file: when the write is refused after a fresh
read, the paragraph is handed over verbatim on the PR rather than routed around.
