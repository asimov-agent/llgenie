# Rebase lane: version three live-only SKILL lines into the tree (#3320)

Measured at canonical `origin/main@ec1bfbbea5c1b42399a308fb580ca97f0feba1fe`, fetched in this run with
`git fetch origin '+refs/heads/main:refs/remotes/origin/main'`; `AGENTS.md` is 109563 b / 1602 l there.
Issue #3320 records that `check-agent-profiles` flags this lane's rebase SKILL as live-ahead-of-tree:
tree 87595 b, live 88320 b, live snapshot `33c00a9b29e1`, live mtime 2026-11-29T13:27:52Z.

## The three lines

A `diff -u tree live` at that base showed exactly three added lines, zero deletions, zero changes:

1. Resolve a `CHANGES.md` rebase conflict with `changes_index.py write`, and prove the union with a
   subset check (`main_rows <= head_rows` AND `old_head_rows <= head_rows`) plus `render()` equality —
   never an exact row-count equality (issue #1245).
2. Re-read the PR's `.head.ref`/`.head.repo` before fetching: a brief can be stale, and a fork-headed
   PR must be lease-pushed to the fork wire, never the canonical branch.
3. Attribute a new-head CI `check-pr-acceptance` violation to the rebase only after reading the
   old-head failing job's own log; an identical violation there is pre-existing and belongs to the
   author/reviewer proof write-back.

All three are durable rebase-lane rules learned live. They are versioned verbatim as a strict append to
the tree SKILL immediately before `## Pitfalls`; the original 87595-byte prefix is untouched. No
`/home/<user>` literal was introduced (#2145) — the added prose contains no home path at all.

## Propagation direction

Sync is tree → live (#1724). This change puts text that is ALREADY live into the versioned tree, so
`make sync-agent-profile PROFILE=llgenie-pr-merge-conflict` is a no-op once the PR lands. No live file
was copied wholesale into the tree, no other lane's profile was touched, and this lane never merges.

## Verification

- `cmp` tree vs live after the edit: byte-identical at 88320 b, rc=0.
- `make check-docs`, `make lint`, `make check-pr-hygiene`,
  `scripts/check_pr_base.py check --base refs/remotes/origin/main --rev HEAD`, and
  `scripts/check_pr_authors.py check --base refs/remotes/origin/main --head HEAD`: rc=0 each.
- `check_agent_profiles.py check` at 2026-11-29T14:12:14Z: 3 findings, all on
  `llgenie-pr-reviever` (another lane's live SKILL and reference note). Zero findings for
  `llgenie-pr-merge-conflict`: the two findings named in #3320 are cleared. Other lanes' drift is
  out of scope here; rc=1 is from those three, not from this change.
- `make sync-agent-profile PROFILE=llgenie-pr-merge-conflict CHECK=1`: rc=0, 42 files byte-identical —
  the one-way sync is a no-op at this head.
- One atomic, allowlisted-author commit on `agents/3320-rebase-skill`, cut from the fetched base;
  no squash of another lane's work, no merge by this lane, no push to `main`.
