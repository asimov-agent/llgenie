# The claim record can carry an in-flight reviewer verdict (issue #3270)

`scripts/bot_claims.py` is the fleet's one machine-readable "someone is on this branch" signal. It
knew five work verbs (`refine|implement|fix|rebase|clean`) and five bot identities, but not the one
case that actually collided: a reviewer writing a verdict back to a PR. The in-flight state lived in
prose and a kanban task outside the repo, so at the measured `origin/main@24d4effaf` a rebase reader
had no way to see that #3262's premise was being rewritten — rebase-bot pushed `edf68d4c` →
`5cb90fef` and the verdict premise was invalidated twice (comments 7252256510, 7252449471).

The change is deliberately small and stays inside the shared state shape:

- `CLAIM_RE` accepts a `verdict` work value; `REVIEWER = "pr-reviever"` is the reviewer identity,
  spelled after the live profile `llgenie-pr-reviever` without "correcting" its typo.
- `claim_comment()` accepts `verdict` and publishes a sentence that names the state ("writing a
  verdict"), so a maintainer and a bot read the same thing the marker says. The marker keeps its own
  `ttl=`/`run=` terms, so nothing about claim liveness was re-opened outside `bot_claims.py`.
- `occupied()` therefore returns a live verdict claim to any reader other than the reviewer, and
  releases it on `bot-done:`, TTL expiry, or run completion — the same rule as every other claim.
  The rebase-bot's own `occupied()` call is where this becomes a stand-down.

The negative control (`tests/test_bot_claims.py::test_a_live_verdict_claim_is_not_released_while_a_rebase_lands`)
is staged: on the base shape `claims()` returns `[]` for the verdict marker and the test REDs (a
rebase reads the PR as free); after the state change the same test GREENs with a fake `gh` proving
the verdict run is live and the reviewer's `bot-done:` proving the release. Both CI run ids are quoted
on issue #3270.

Out of scope: the reviewer's marker publication (sibling issue), the rebase reader's wiring (sibling
issue), #3257's CI-check deferral, and any dispatch or merge.
