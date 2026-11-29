# inflight-verdict-claim — proposal

Issue: [#3270](https://github.com/asimov-agent/llgenie/issues/3270)

## Why

`scripts/bot_claims.py` is the fleet's one machine-readable "someone is on this branch" signal, but
its vocabulary cannot describe the one coordination case that actually collided. `CLAIM_RE` only
parses `refine|implement|fix|rebase|clean` and the bot registry has no reviewer identity, so an
in-flight reviewer verdict exists only as prose and a kanban task outside the repo. At the measured
sha rebase-bot could not see the verdict being written back for #3262 and pushed `edf68d4c` →
`5cb90fef`, invalidating the verdict premise twice. A rebase looks like a free claim.

## What Changes

- The claim marker's state shape accepts a `verdict` work value and the `pr-reviever` reviewer
  identity (profile id kept verbatim). `claims()` parses it with its own `ttl=`/`run=` terms.
- The published comment names the state in human words ("writing a verdict"), so a reader sees an
  in-flight verdict rather than a bot "verdicting" the branch.
- `occupied()` returns a live verdict claim to a reader other than the reviewer, and releases it on
  `bot-done:`, TTL expiry, or run completion — exactly the liveness rule every other claim uses.
- A negative-control test proves a verdict-gated claim is not released while a rebase lands: it
  REDs on the base shape (`claims()` returns no verdict claim) and GREENs once the state is added.

## Not covered

- Rebase-bot's CI-check deferral bookkeeping (#3257) and the rebase sweep itself are unchanged.
- The sibling producer (reviewer publishes the marker) and consumer (rebase reader wires it in) are
  separate issues; this change ships only the shared state shape.
- No dispatch, no other lane's SOUL, no merge.
