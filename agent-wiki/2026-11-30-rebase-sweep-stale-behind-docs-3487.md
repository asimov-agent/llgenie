# Rebase-sweep stale-behind readout is now in the gate-contract docs — 2026-11-30

## What changed

Measured at freshly fetched canonical `origin/main=de3a0b22483a769fd81e4eb7278bc286b1bb6649`
(API sha == forced `git fetch origin +refs/heads/main:refs/remotes/origin/main` == `git ls-remote`;
AGENTS.md 109563 bytes / 1602 lines). The dispatch anchor `d0d2cc7ea7` was one merge behind.
At that sha, `grep -icE 'stale-behind|deferred=stale|behind-by|next-owner'` returned 0 on
`docs/BOTS.md`, `docs/ARCHITECTURE.md`, `AGENTS.md` and `README.md`: merge `de07b1287` (#3316)
added a read-only output contract to the rebase sweep but only its own note trio carried it.

This doc-only change extends the written contract in two files:

- `docs/BOTS.md` — the generated `make rebase-bot-sweep` target row now names the read-only
  `deferred=stale-behind` lines and the `stale-behind=N` count on the persisted artifact's first
  line, citing #3316 at `d0d2cc7ea7efa14e92641ceed5b1e7b745120737`; the rebase-bot paragraph gains
  a third deferral class with all four suppressing seams (behind-by >= 5, no live `bot-claim:`,
  no active landing task, no check-run in flight), the named
  `next-owner=llgenie-ci-pipelines-maintainer` / `next-event=next-main-move`, the verbatim
  artifact copy, and the no-rebase-for-staleness rule (#1015). Because that table is generated
  from the Makefile `##` help lines (`check_docs.bots_table`, issue #681), the `##` help line in
  `mk/bots.mk` carries the same clause; its recipe is byte-identical.
- `docs/ARCHITECTURE.md` — the rebase-sweep mention carries the same additive clause so the two
  governing docs describe one contract.

## Why

The make-target table and the rebase-bot paragraph are what a planner or reviewer reads to predict
what the sweep reports. A `MERGEABLE`-but-5+-behind PR with no claim, landing task or live run was
invisible as a deferral class in those docs, and the named next owner/event travelled only in
code. This is the #3099 / #3480 / #3483 shape: a `change→note` row is not evidence the governing
doc changed.

## Decisions

- **Additive only.** The existing `UNKNOWN` re-query, check-in-flight deferral, daily cap, claim
  rules and #1015 semantics are left verbatim; the `mk/bots.mk` change is a `##` help-line comment
  only, with the recipe byte-identical. No gate behaviour, workflow, script or test is touched.
- **Reference, do not duplicate, #3316's record.** The existing
  `agent-wiki/2026-11-29-stale-behind-readout-3316.md` note and its `docs/changes.d/` row stay
  byte-identical; this change adds its own note and one index row because `check-docs` requires a
  note for a `docs/**` diff and one change owns one row.
- **Subset, not a count.** The prose names the output class and its suppressing seams rather than
  asserting a total number of deferral classes that a later merge could make wrong by addition.

## Verification

Measured at the PR head with the commands in the PR body: `grep -c 'stale-behind'` is non-zero in
both `docs/BOTS.md` and `docs/ARCHITECTURE.md`; the changed-path diff is limited to the two docs,
`mk/bots.mk`'s help comment, this note, its `docs/changes.d/` fragment and the rendered `CHANGES.md`
row; and the local gate battery exits 0.

Issue #3487 is the only vehicle for this doc gap; no PR existed at claim time and no second PR is
opened. Closes #3487 on merge.
